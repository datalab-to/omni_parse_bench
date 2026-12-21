"""`match` fold propositions: case folding, compatibility decompositions, script punctuation,
CJK/Arabic/Thai, and equivariance (`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import functools
import glob
import json
import os
import random
import re
import sys

import pytest
import regex
import unicodedata2 as unicodedata
from hypothesis import example, given, settings
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.chain.cell_build.units import is_unit_token
from omni_parse_bench.reading import classes, fold, ucd, views
from omni_parse_bench.reading.classes import (
    CHECKBOX_KEY,
    CHECKED_KEY,
    CROSS_KEY,
    SCRIPT_PUNCT,
    TICK_KEY,
    UNCHECKED_KEY,
)
from omni_parse_bench.reading.reader import combs
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    lint,
    ops,
    repeat,
    schema,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import (
    tests as T,
)

from .conftest import witness_check, witness_note
from .registry import (
    CountingScorer,
    ans_html,
    check_witness,
    esc,
    load_examples_json,
    mismatch,
    mk_test,
    run_examples,
    run_law,
    verdict_word,
)

EQUIVALENT_FOLD_EXAMPLES = load_examples_json("equivalent_folds.json")

WORD_CASE_EXAMPLES = load_examples_json("word_case.json")


def _has_exact_unit_or_comb(x: str) -> bool:
    """Whether `x` carries an exact-case unit token or a case-sensitive comb field."""
    tokens = chain.tokens_of_gold(x)
    if any(is_unit_token(tokens, i) for i in range(len(tokens))):
        return True
    return bool(combs._RUN.search(x.upper())) != bool(combs._RUN.search(x.lower()))


@given(st.sampled_from(["a{}b", "x a{} b", "日{}本"]), st.sampled_from([("。", "."), ("、", ",")]))
def test_the_ideographic_full_stop_and_comma_fold_only_between_two_digits(form, marks):
    """。/、 stay distinct in the folded level and between digits; between words
    they equal ./, at folded only."""
    own, ascii_mark = marks
    tail = "5" if own == "。" else "500"
    assert chain.fold_text("3" + own + tail) == "3" + own + tail
    assert own == "。" or (chain.fold_text("3、5") == "3、5" and chain.fold_text("3、5000") == "3、5000")
    assert chain.fold_text(form.format(own)) == form.format(own).lower()
    # Proposition "Script punctuation equals its Latin counterpart at folded and differs at cased"
    assert not text_claims.present(
        schema.Present(schema.Text(form.format(own), 0, exact_case=True)),
        views.html(f"<p>{form.format(ascii_mark)}</p>"),
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(form.format(own), 0)),
        views.html(f"<p>{form.format(ascii_mark)}</p>"),
    )[0]
    full = {".": "．", ",": "，"}[ascii_mark]
    assert text_claims.present(
        schema.Present(schema.Text(form.format(full), 0)),
        views.html(f"<p>{form.format(ascii_mark)}</p>"),
    )[0]


_LI_INVISIBLE = st.sampled_from(["\u00ad", "\u200e", "\u200f", "\u2060", "\ufeff", "\u200b"])

_LI_CODES = st.sampled_from(["A12B", "1A2", "10AUG23", "LM317T", "04FEB16", "B52", "abc123", "X9Y8Z7"])


@given(_LI_CODES, _LI_INVISIBLE, st.integers(0, 10), st.sampled_from(["page", "gold", "both"]))
def test_an_invisible_character_inside_a_token_never_changes_a_verdict(code, mark, at, where):
    """An invisible character (soft hyphen, ZWSP, BOM, LRM/RLM) inside a token never changes a match."""
    at = at % (len(code) + 1)
    marked = code[:at] + mark + code[at:]
    gold = marked if where in ("gold", "both") else code
    page = marked if where in ("page", "both") else code
    assert text_claims.present(
        schema.Present(schema.Text(gold, 0)), views.html(f"<p>{esc(f'see {page} here')}</p>")
    )[0]


@given(_LI_CODES, _LI_INVISIBLE, st.integers(0, 10), st.integers(0, 1))
def test_an_invisible_character_does_not_hide_a_changed_code(code, mark, at, how):
    """An invisible character inside a mutated code never makes it match the original."""
    at = at % (len(code) + 1)
    k = at % len(code)
    wrong = code[:k] + "#" + code[k + 1 :] if how == 0 else code[:k] + code[k + 1 :]
    marked = wrong[: at % (len(wrong) + 1)] + mark + wrong[at % (len(wrong) + 1) :]
    assert not text_claims.present(
        schema.Present(schema.Text(code, 0)), views.html(f"<p>{esc(f'see {marked} here')}</p>")
    )[0]


def _first_ordinary_word(txt: str) -> re.Match[str] | None:
    if "$" in txt or _has_exact_unit_or_comb(txt):
        return None
    return next(
        (m for m in re.finditer(r"\b[A-Za-z]{3,}\b", txt) if not any(ch in m.group(0) for ch in "İıß")),
        None,
    )


def test_ordinary_word_case_is_ignored_at_folded_and_exact_at_cased():
    """Ordinary word case is ignored at folded; at cased a case change costs 1 edit (fails k=0, passes
    k=1)."""

    def check(t, p, sc: CountingScorer):
        txt = p.claim_text
        assert txt is not None
        word_m = _first_ordinary_word(txt)
        assert word_m is not None
        if p.point == "Cased" and p.k == 0:
            # Flip one letter's case: must fail at k=0 and pass at k=1
            i = word_m.start()
            one_flip = f"<p>{esc(txt[:i] + txt[i].swapcase() + txt[i + 1 :])}</p>"
            if sc.verdict({"html": one_flip}, t)[0]:
                return mismatch(one_flip, "fail", "pass", f"Cased k=0 ignored case flip at pos {i}")
            try:
                t_k1 = mk_test(
                    f"{t.id}_ck1", "present", {"content": {"text": txt, "max_diffs": 1, "exact_case": True}}
                )
            except ValueError as exc:
                return mismatch(
                    one_flip, "pass at Cased k=1", f"ValueError({exc})", "a case change at Cased costs 1 edit"
                )
            ok1, why1 = sc.verdict({"html": one_flip}, t_k1)
            if not ok1:
                return mismatch(
                    one_flip, "pass", "fail", why1 or "single-letter case flip at Cased should cost 1 edit"
                )
            return None
        html = f"<p>{esc(txt[: word_m.start()] + word_m.group(0).swapcase() + txt[word_m.end() :])}</p>"
        ok, why = sc.verdict({"html": html}, t)
        if p.point == "Words" and not ok:
            return mismatch(
                html, "pass", "fail", why or f"Words failed on case toggle of {word_m.group(0)!r}"
            )
        return None

    run_law(
        law_name="ordinary_word_case_is_ignored_at_words_and_exact_at_cased",
        statement=(
            "Toggling an ordinary word's case preserves a match at Words and breaks an exact match at Cased."
        ),
        home="match",
        cost_contract="O(1)·V (1 call)",
        domain=lambda p, t: (
            p.preset == "present.text"
            and p.point in ("Cased", "Words")
            and p.claim_text is not None
            and _first_ordinary_word(p.claim_text) is not None
        ),
        check=check,
    )
    run_examples(
        law_name="ordinary_word_case_is_ignored_at_words_and_exact_at_cased__examples",
        statement=(
            "Toggling an ordinary word's case preserves a match at Words and breaks an exact match at Cased."
        ),
        home="match",
        cost_contract=f"O(1)·V ({len(WORD_CASE_EXAMPLES)} witnesses)",
        examples=WORD_CASE_EXAMPLES,
        check=check_witness,
    )


@pytest.mark.parametrize("point", ["Words", "Cased"])
def test_a_final_sigma_and_sigma_differ_at_cased_and_are_equal_at_folded(point):
    def present(claim, html):
        text = schema.Text(claim, 0, exact_case=point == "Cased")
        return text_claims.present(schema.Present(text), views.html(html))[0]

    want = point == "Words"
    for a, b in (("λόγοσ", "λόγος"), ("λόγος", "λόγοσ")):
        got = present(a, f"<p>{b}</p>")
        with witness_check(locals()):
            assert got is want, (
                f'Proposition "Ordinary word case is ignored at folded and exact at cased": '
                f"{a!r} in {b!r}, {point}: {got}"
            )


_NUMERAL_SYSTEMS = [
    ("ascii", "0123456789"),
    ("fullwidth", "０１２３４５６７８９"),
    ("arabic_indic", "٠١٢٣٤٥٦٧٨٩"),
    ("persian_ext_arabic_indic", "۰۱۲۳۴۵۶۷۸۹"),  # U+06F0..U+06F9 (Persian / Extended Arabic-Indic)
    ("devanagari", "०१२३४५६७८९"),
    ("bengali", "০১২৩৪৫৬৭৮৯"),
    ("tamil", "௦௧௨௩௪௫௬௭௮௯"),
    ("thai", "๐๑๒๓๔๕๖๗๘๙"),
    ("lao", "໐໑໒໓໔໕໖໗໘໙"),
    ("khmer", "០១២៣៤៥៦៧៨៩"),
    ("myanmar", "၀၁၂၃၄၅၆၇၈၉"),
]


def _trans_digits(s: str, digs: str) -> str:
    return s.translate(str.maketrans("0123456789", digs))


_CJK_NUMBERS = st.sampled_from(["1.115", "5795", "12.5", "0.36", "2023", "47", "3,456"])

_CJK_BEFORE = st.sampled_from(["市场", "の", "第", "約"])

_CJK_AFTER = st.sampled_from(["亿美元", "万", "千", "円", "个", "年", "人"])

_CJK_SPACES = st.sampled_from(["", " "])


@given(_CJK_NUMBERS, _CJK_BEFORE, _CJK_AFTER, _CJK_SPACES, _CJK_SPACES)
def test_a_space_between_a_cjk_character_and_a_number_never_changes_the_verdict(
    number, before, after, sp1, sp2
):
    """A CJK character bounds a number as a space does, with or without an explicit space."""
    test = schema.Present(schema.Number(number))
    assert text_claims.present(test, views.html(f"<p>{before} {number} {after}</p>"))[0]
    html = f"<p>{before}{sp1}{number}{sp2}{after}</p>"
    assert text_claims.present(test, views.html(html))[0], html


_FOLD_FAMILIES = [
    # raised dot: no global fold to `.`; E is not e in a number
    ("raised-dot-is-not-a-point", "2.3", "2·3", False, False),
    ("raised-dot-is-not-a-point-reverse", "2·3", "2.3", False, False),
    ("cjk-middle-dots-are-one-dot", "2·3", "2・3", True, True),
    ("exponent-marker-case-kept", "1.2E-5", "1.2e-5", False, False),
    ("exponent-marker-case-kept-reverse", "1.2e-5", "1.2E-5", False, False),
    # bullets: a role of a line start, never a fold
    ("bullet-is-free-at-a-line-start", "• Item", "Item", True, True),
    # one to three letters beside a number keep their case, trailing side
    ("unit-case-exact", "2D", "2d", False, False),
    # a spaced run is an ordinary word: its case folds at folded (A6) and is exact at cased
    ("unit-case-folds-spaced-at-words", "5 kg", "5 KG", True, False),
    ("unit-letter-changed", "1 May", "1 Mya", False, False),
    # enclosed numerals: circled stay, parenthesized and full-stop fold
    ("circled-numeral-kept", "①", "1", False, False),
    ("parenthesized-numeral-folds", "⑴", "(1)", True, True),
    ("full-stop-numeral-folds", "⒈", "1.", True, True),
    # look-alikes fold only in a quantity or code token
    ("lookalike-in-a-code", "5х3", "5x3", True, True),
    ("lookalike-in-a-code-glued", "А1", "A1", True, True),
    ("lookalike-in-a-word", "хорошо", "xopowo", False, False),
    ("lookalike-in-a-short-word", "Аб", "Ab", False, False),
    # NFKC exemptions and compatibility forms
    ("curled-beta-is-beta", "ϐ", "β", True, True),
    ("long-s-is-s", "ſ", "s", True, True),
    ("degree-celsius", "℃", "°C", True, True),
    ("square-kg", "㎏", "kg", True, True),
    # leaders: a run of one repeated symbol; mixed runs are no leader
    ("leader-run", "a ..... 5", "a 5", True, True),
    ("dash-leader-run", "a ---- 5", "a 5", True, True),
    ("mixed-run-is-no-leader", "a .-.- 5", "a 5", False, False),
    ("three-dots-are-no-leader", "a ... 5", "a 5", False, False),
    # quotes: high marks fold; low marks, guillemets and modifier letters stay
    ("high-double-quotes", '"x"', "“x”", True, True),
    ("high-single-quotes", "'x'", "‘x’", True, True),
    ("modifier-apostrophe", "'x", "ʼx", True, True),
    ("acute-is-a-quote", "'hello'", "´hello´", True, True),
    ("grave-is-a-quote", "'hello'", "`hello`", True, True),
    ("prime-is-a-quote", "'hello'", "′hello′", True, True),
    ("reversed-comma-is-a-quote", "'hello'", "‛hello‛", True, True),
    ("double-prime-is-a-double-quote", '"hello"', "″hello″", True, True),
    ("reversed-double-quote-is-a-double-quote", '"hello"', "‟hello‟", True, True),
    ("devanagari-double-danda-is-a-full-stop", "a ॥ b", "a . b", True, False),
    ("armenian-full-stop-is-a-full-stop", "a։b", "a.b", True, False),
    ("armenian-full-stop-is-no-colon", "a։b", "a:b", False, False),
    ("double-danda-is-no-bar", "a ॥ b", "a | b", False, False),
    ("thai-sara-am-encodings-agree", "น้ำ", "น้ํา", True, True),
    ("low-quotes-stay", '"x"', "„x“", False, False),
    ("guillemets-stay", '"x"', "«x»", False, False),
    ("modifier-turned-comma-stays", "'x", "ʻx", False, False),
    ("modifier-vertical-line-stays", "'x", "ˈx", False, False),
    ("modifier-half-rings-stay", "'x", "ʿx", False, False),
    # arrows fold only when visually alike
    ("heavy-arrow", "→", "➔", True, True),
    ("long-arrow", "→", "⟶", True, True),
    ("arrowhead-variant-folds", "→", "➜", True, True),
    ("heavy-left-arrow", "←", "⬅", True, True),
    ("long-left-arrow", "←", "⟵", True, True),
    ("heavy-up-arrow", "↑", "⬆", True, True),
    ("heavy-down-arrow", "↓", "⬇", True, True),
    ("mapsto-arrow-stays", "→", "↦", False, False),
    ("double-left-arrow-stays", "←", "⇐", False, False),
    ("arrows-of-two-directions-differ", "→", "⬅", False, False),
    # an inner hyphen between two letters is a word edge, a line-end wrap is not
    ("inner-hyphen-is-an-edge-lowercase", "toxic", "non-toxic", True, True),
    ("inner-hyphen-is-an-edge-capital", "Surgeon", "Art-Surgeon", True, True),
    ("inner-hyphen-gold-finds-its-page", "non-toxic", "non-toxic", True, True),
    ("line-end-wrap-is-no-edge", "peace", "peace- makers", False, False),
    ("double-arrow-stays", "→", "⇒", False, False),
    ("tailed-arrow-stays", "→", "↣", False, False),
    ("two-headed-arrow-stays", "→", "↠", False, False),
    ("squiggle-arrow-stays", "→", "⇝", False, False),
    # style projection: a plain bold or italic letter or digit is the plain one; double-struck is its own cell
    ("bold-letter", "x", "𝐱", True, True),
    ("bold-digit", "1", "𝟏", True, True),
    ("segmented-digit", "1", "🯱", True, True),
    ("double-struck-letter-is-its-own-cell", "A", "𝔸", False, False),
]




_LAW_ROWS = [
    ("slash-chain-date-is-atomic", "2024", "12/03/2024", False),
    ("slash-chain-is-atomic", "3", "1/2/3", False),
    ("slash-chain-parts-are-not-a-fraction", "2/3", "1/2/3", False),
    ("slash-chain-itself", "1/2/3", "1/2/3", True),
    ("fraction-parts-match-alone", "2", "1/2", True),
    ("raised-digit-after-bare-letters-is-an-optional-mark", "p", "p¹", True),
    ("raised-digit-after-bare-letters-in-sup", "No", "No<sup>1</sup>", True),
    ("plain-glued-digit-is-the-codes", "kg", "kg5", False),
    ("unit-glued-across-cells-is-no-text", "10kg", "<table><tr><td>10</td><td>kg</td></tr></table>", False),
    ("comb-of-two-is-no-comb", "aa", "A A", False),
    ("comb-of-two-digits-is-no-comb", "12", "1 2", False),
    ("comb-of-three", "abc", "A B C", True),
    ("hat-accent-is-the-combining-mark", "x\u0302", "$\\hat{x}$", True),
    ("hat-accent-is-not-the-bare-letter", "x", "$\\hat{x}$", False),
    ("vec-accent-is-the-combining-arrow", "x\u20d7", "$\\vec{x}$", True),
    ("vec-accent-is-not-the-bare-letter", "x", "$\\vec{x}$", False),
    ("struck-run-glued-in-a-word-without-it", "aa", "a<s>b</s>a", True),
    ("struck-run-glued-in-a-word-with-it", "aba", "a<s>b</s>a", True),
    ("struck-run-glued-in-a-word-is-no-edge", "a", "a<s>b</s>a", False),
    ("unit-case-stays-exact-beside-a-struck-run", "7a", "<s>b</s>7A", False),
    ("unit-case-beside-a-struck-run-as-written", "7A", "<s>b</s>7A", True),
    ("unit-case-beside-a-spaced-struck-run", "7a", "<s>b</s> 7A", False),
]


@pytest.mark.parametrize("case,claim,page,found", _LAW_ROWS, ids=[r[0] for r in _LAW_ROWS])
def test_each_named_reading_finds_exactly_what_it_reads(case, claim, page, found):
    """Proposition: Each fold family folds exactly the set it names (a slash chain is one token; a superscript
    digit after bare letters is an optional mark; a comb is three or more boxes; an accent is the letter and
    its combining mark; a struck run glued in a word gives the word with and without it)."""
    html = page if page.startswith("<table") else f"<p>{page}</p>"
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(html))[0]
    with witness_check(locals()):
        assert got is found, (case, claim, page, got, found)


_WORDS_LETTERS = [
    # (claim, page, budget, found at folded): two letter cells meet at folded when they meet as written at
    # cased
    # or when their folded compared forms are equal and neither keeps its case;
    # a glued unit letter keeps its case
    ("мир H₂O", "мирH₂O", 0, False),
    ("мир H₂O", "мирH₂O", 1, True),
    ("(NH₄)₂SO₄", "(NH4)2SO4", 0, True),
    ("2D", "2d", 0, False),
    ("2D", "2d", 2, False),
    # both directions: the page's letters as written meet the claim's
    ("мирH₂O", "мир H₂O", 1, True),
    ("(NH4)2SO4", "(NH₄)₂SO₄", 0, True),
    ("2d", "2D", 0, False),
]




_VOWEL_MARKS = [
    # (gold, page, found): a vowel mark is a skippable cell: absent from the page is free, an extra or wrong
    # one costs
    ("كِتاب", "كتاب", True),
    ("كتاب", "كِتاب", False),
    ("كِتاب", "كُتاب", False),
    ("كِتاب", "كِتاب", True),
    ("שָׁלוֹם", "שלום", True),
    ("שלום", "שָׁלוֹם", False),
    ("שָׁלוֹם", "שֻׁלוֹם", False),
]


@pytest.mark.parametrize("gold,page,found", _VOWEL_MARKS)
def test_a_vowel_mark_is_a_skippable_cell(gold, page, found):
    """Proposition: Each fold family folds exactly the set it names (vowel marks are optional
    sites: absent from the page is free, present on both must match, an extra or wrong one costs)."""
    text = schema.Text(gold, 0)
    got = text_claims.present(schema.Present(text), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (gold, page, got, found)


@functools.lru_cache(maxsize=1)
def _unicode_script_glyphs():
    glyphs = {}
    for codepoint in range(sys.maxunicode + 1):
        glyph = chr(codepoint)
        decomposition = unicodedata.decomposition(glyph).split()
        if len(decomposition) == 2 and decomposition[0] in ("<super>", "<sub>"):
            base = chr(int(decomposition[1], 16))
            if unicodedata.category(base)[0] == "L" or unicodedata.category(base) == "Nd":
                form = "raised" if decomposition[0] == "<super>" else "lowered"
                glyphs.setdefault((base, form), []).append(glyph)
    return glyphs






_UNICODE_SCRIPTS = [
    ("latin", "alpha", "ALPHA", "alpho", "x", True, "hydro", "gen", "Art", "Surgeon"),
    ("greek", "λόγος", "ΛΌΓΟΣ", "λόγον", "α", True, "λόγο", "σχολή", "Λόγος", "Βήτα"),
    ("cyrillic", "москва", "МОСКВА", "москву", "а", True, "само", "анализ", "Москва", "Город"),
    ("armenian", "երևան", "ԵՐԵՒԱՆ", "երևակ", "ա", True, "ինքն", "ագիտ", "Երևան", "Քաղաք"),
    ("arabic", "القاهرة", None, "القاهره", "ب", True, "القاه", "رة", "القاهرة", "مصر"),
    ("hebrew", "ירושלים", None, "ירושלימ", "א", True, "ירוש", "לים", "ירושלים", "תל"),
    ("devanagari", "नमस्ते", None, "नमस्ता", "क", True, "नम", "स्ते", "नमस्ते", "भारत"),
    ("georgian", "თბილისი", None, "თბილისა", "ა", True, "თბი", "ლისი", "თბილისი", "ბათუმი"),
    ("hangul", "대한민국", None, "대한민구", "가", False, "대한", "민국", "대한", "민국"),
    ("thai", "กรุงเทพ", None, "กรุงเทา", "ก", False, "กรุง", "เทพ", "กรุง", "เทพ"),
    ("cjk", "北京市", None, "北京县", "人", False, "北京", "市", "北京", "上海"),
]


@given(st.sampled_from(_UNICODE_SCRIPTS))
def test_matching_obeys_the_same_laws_across_every_unicode_script(script):
    """All 6 text types, case, budget, word-edge, block breaks, and _cap_edge hold across 11 scripts."""
    name, word, upper, edit1, glue, spaced, wrap_a, wrap_b, cmp_a, cmp_b = script
    assert text_claims.present(schema.Present(schema.Text(word, 0)), views.html(f"<p>{word}</p>"))[0]
    assert text_claims.present(
        schema.Present(schema.Text(word, 0, exact_case=True)), views.html(f"<p>{word}</p>")
    )[0]
    assert not text_claims.present(schema.Present(schema.Text(word, 0)), views.html(f"<p>{edit1}</p>"))[0]
    assert text_claims.present(schema.Present(schema.Text(word, 1)), views.html(f"<p>{edit1}</p>"))[0]
    if upper is not None:
        assert text_claims.present(schema.Present(schema.Text(word, 0)), views.html(f"<p>{upper}</p>"))[0]
        assert not text_claims.present(
            schema.Present(schema.Text(word, 0, exact_case=True)), views.html(f"<p>{upper}</p>")
        )[0]
    assert not text_claims.absent(schema.Absent(schema.Text(word, 0)), views.html(f"<p>{word}</p>"))[0]
    assert text_claims.present(schema.Present(schema.Number("42")), views.html(f"<p>{word} 42 {word}</p>"))[0]
    assert text_claims.order(text_claims.Order(word, cmp_b, 0), views.html(f"<p>{word}</p><p>{cmp_b}</p>"))[0]
    assert repeat.repeat(repeat.Repeat(schema.Text(word, 0), 2), views.html(f"<p>{word}</p><p>{word}</p>"))[0]
    assert blank_fields.blank_after(
        blank_fields.BlankField(schema.Text(f"{word}:", 0), stops=(schema.Text(f"{cmp_b}:", 0),)),
        views.html(f"<p>{word}: ____</p><p>{cmp_b}: x</p>"),
    )[0]
    if spaced:
        assert not text_claims.present(
            schema.Present(schema.Text(word, 0)), views.html(f"<p>{glue}{word}</p>")
        )[0]
        assert text_claims.present(
            schema.Present(schema.Text(f"{wrap_a}{wrap_b}", 0)),
            views.html(f"<p>{wrap_a}-<br>{wrap_b}</p>"),
        )[0], f"br-wrap join failed for {name}"
        assert text_claims.present(
            schema.Present(schema.Text(wrap_b, 0)),
            views.html(f"<p>{wrap_a}-</p><p>{wrap_b}</p>"),
        )[0], f"a block-end hyphen wrapped the next block's word in {name}"  # (a wrap is inside one block)
        assert text_claims.present(
            schema.Present(schema.Text(cmp_b, 0)),
            views.html(f"<p>{cmp_a}-{cmp_b}</p>"),
        )[0], f"inner hyphen word edge failed for {name}"
        assert text_claims.present(
            schema.Present(schema.Text(f"{cmp_a}-{cmp_b}", 0)),
            views.html(f"<p>{cmp_a}-{cmp_b}</p>"),
        )[0], f"inner hyphen whole compound failed for {name}"


def test_fold_witnesses():
    """Fold witnesses preserve exact folded outputs."""
    for name, ex in load_examples_json("whole_match_and_fold.json").items():
        if ex["kind"] == "textfold.fold":
            with witness_check(locals()):
                assert chain.fold_text(ex["input"]) == ex["expect"], name


def test_whole_match_and_fold_witnesses():
    """Whole-region and custom-rule ops.match witnesses preserve exact matching invariants."""
    rules = chain.RULES
    for name, ex in load_examples_json("whole_match_and_fold.json").items():
        if ex["kind"] != "ops.match":
            continue
        kw: dict[str, object] = {"whole": ex["whole"]}
        if not ex["whole"]:
            kw["rules"] = rules
        got = bool(
            ops.match(
                chain.tokens_of_gold(ex["gold"]),
                chain.tokens_of_output(ex["html"]),
                ex["point"],
                ex["k"],
                **kw,
            )
        )
        with witness_check(locals()):
            assert got is ex["expect"], name


def _found_at(claim, page, k, point):
    test = schema.Present(schema.Text(claim, k, exact_case=point == "Cased"))
    return text_claims.present(test, views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "claim,page,k,found",
    [
        ("ß", "x", 0, False),
        ("ß", "x", 1, True),  # one cell at every level: one edit
        ("ß", "ss", 1, None),
    ],
)
def test_a_fold_never_changes_how_many_cells_a_page_has(claim, page, k, found, point):
    """Proposition: A fold never changes how many cells a page has (`ß` is one cell at every level, and its
    compared form at Folded is `ss`). RED today: `ß` on `x` costs two edits at folded."""
    if found is None:  # `ß` is `ss` at folded and not at cased
        found = point == "Words"
        k = 0
    got = _found_at(claim, page, k, point)
    with witness_check(locals()):
        assert got is found, (claim, page, k, point, got, found)


def test_equivalent_folds_preserve_a_match():
    """Rewriting an output into an equivalent folded form at the claim's level preserves the verdict."""

    def check(t, p, sc: CountingScorer):
        base = ans_html(t)
        ok0, why0 = sc.verdict({"html": base}, t)
        if not ok0:
            return mismatch(base, "pass", "fail", why0 or "base answer failed")
        nfd = unicodedata.normalize("NFD", base)
        if nfd != base:
            ok, why = sc.verdict({"html": nfd}, t)
            if ok != ok0:
                return mismatch(nfd, verdict_word(ok0), verdict_word(ok), why or "NFD fold changed verdict")
        if " " in base:
            spaced = base.replace(" ", "   ", 1)
            ok, why = sc.verdict({"html": spaced}, t)
            if ok != ok0:
                return mismatch(
                    spaced, verdict_word(ok0), verdict_word(ok), why or "whitespace run changed verdict"
                )
        if t.equiv and p.preset == "present.text" and p.claim_text is not None:
            for cls in t.equiv.classes:
                a, b = cls[0], cls[1]
                if a in p.claim_text:
                    html = f"<p>{esc(p.claim_text.replace(a, b, 1))}</p>"
                    ok, why = sc.verdict({"html": html}, t)
                    if ok != ok0:
                        witness_note(
                            mismatch(
                                html,
                                verdict_word(ok0),
                                verdict_word(ok),
                                why or f"declared equiv {a!r}->{b!r} changed verdict",
                            ),
                            locals(),
                        )
                    break
        return None

    run_law(
        law_name="equivalent_folds_preserve_a_match",
        statement=(
            "Rewriting an output into an equivalent folded form at the claim's point preserves the verdict."
        ),
        home="match",
        cost_contract="O(F·s)·V (2-4 calls)",
        domain=lambda p, t: p.kind == "text",
        check=check,
    )
    run_examples(
        law_name="equivalent_folds_preserve_a_match__examples",
        statement=(
            "Rewriting an output into an equivalent folded form at the claim's point preserves the verdict."
        ),
        home="match",
        cost_contract=f"O(1)·V ({len(EQUIVALENT_FOLD_EXAMPLES)} witnesses)",
        examples=EQUIVALENT_FOLD_EXAMPLES,
        check=check_witness,
    )


_FR_LATIN = st.text("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=2, max_size=6)

_FR_ARABIC = st.text("كتابمدرسة", min_size=2, max_size=5)

_FR_NUMBERS = st.tuples(st.integers(1, 99), st.integers(100, 999)).map(lambda t: f"{t[0]}'{t[1]}.00")


@given(st.lists(st.one_of(_FR_LATIN, _FR_ARABIC, _FR_NUMBERS), min_size=2, max_size=4), st.integers(0, 2))
def test_rewriting_a_text_by_the_fold_never_changes_a_verdict(words, k):
    """Inserting Arabic tatweels or swapping straight/typographic number apostrophes preserves verdicts."""
    plain = " ".join(words)
    fancy = " ".join("ـ".join(w) if not w.isascii() else w.replace("'", "’") for w in words)
    assert text_claims.present(schema.Present(schema.Text(plain, k)), views.html(f"<p>{plain}</p>"))[0]
    for gold in (plain, fancy):
        for page in (plain, fancy):
            with witness_check(locals()):
                assert text_claims.present(
                    schema.Present(schema.Text(gold, k)), views.html(f"<p>{page}</p>")
                )[0]


@given(st.sampled_from(["צה{}ל", "רא{}ח", "עו{}ד"]), st.booleans(), st.booleans())
def test_the_hebrew_gershayim_is_not_the_ascii_double_quote(form, gold_gershayim, page_gershayim):
    """Hebrew gershayim (״) and ASCII double quote (\") stay distinct in the fold."""
    mark = {True: "״", False: '"'}
    gold, page = form.format(mark[gold_gershayim]), form.format(mark[page_gershayim])
    got = text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]
    assert got == (gold_gershayim == page_gershayim), (gold, page)


_FOLD_CONTAINERS = [
    "<p>{}</p>",
    "<table><tr><td>{}</td></tr></table>",
    "<ul><li>{}</li></ul>",
    "<div>{}</div>",
    "<figure><figcaption>{}</figcaption></figure>",
]

_FOLD_ROWS = [
    ("Smith and Jones", "Smith[1] and Jones", True),
    ("Smith and Jones", "Smith[^1] and Jones", True),
    ("Smith and Jones", "Smith<sup>1</sup> and Jones", True),
    ("Smith and Jones", "Smith* and Jones", True),
    ("developers", "develop- ers", True),
    ("DEVELOPERS", "DEVELOP- ERS", True),
    ("1,240¹", "1,240<sup>1</sup>", True),
    ("1½", "1½", True),
    ("Name x", "Name .... x", True),
    ("Name x", "Name …… x", True),
    ("Name .... x", "Name x", True),
    ("foo bar", "foo___bar", False),
    ("foo___bar", "foo___bar", True),
    ("wait...", "wait", False),
    ("wait...", "wait...", True),
]


@given(st.sampled_from(_FOLD_ROWS))
def test_what_the_docs_decide_about_a_fold_holds_in_every_container(row):
    """Proposition: Same rendering, same verdict (across 5 HTML containers)."""
    gold, page, expect = row
    for container in _FOLD_CONTAINERS:
        with witness_check(locals()):
            assert text_claims.found(schema.Text(gold, 0), views.html(container.format(page)))[0] is expect


_AR_DUAL = "بتثجحخسشصضطظعغفقلمنهپچگ"

_AR_RIGHT = "اداذرزو"

_AR_LETTERS = st.text(_AR_DUAL, min_size=1, max_size=3)


def _ar_verdicts(gold: str, page: str) -> list[bool]:
    v = views.html(f"<p>{page}</p>")
    return [
        text_claims.present(schema.Present(schema.Text(gold, 0)), v)[0],
        repeat.repeat(repeat.Repeat(schema.Text(gold, 0), 1), v)[0],
        text_claims.present(schema.Present(schema.Text(gold, 0, exact_case=True)), v)[0],
    ]


@given(
    _AR_LETTERS, _AR_LETTERS, st.sampled_from(["yeh", "kaf", "maksura-final", "maksura-alone"]), st.booleans()
)
def test_letters_that_draw_one_glyph_at_a_position_are_one_letter_there(before, after, kind, swap):
    """Proposition: Same rendering, same verdict (from test_arabic_joining.py — visual equivalence)."""
    yeh, ayeh, maks, kaf, akaf = "ی", "ي", "ى", "ک", "ك"
    if kind == "yeh":
        a, b = before + ayeh + after, before + yeh + after
    elif kind == "kaf":
        a, b = before + akaf + after, before + kaf + after
    elif kind == "maksura-final":
        a, b = before + maks, before + yeh
    else:
        a, b = maks, yeh
    for gold, page in ((a, b), (b, a)) if swap else ((a, b),):
        with witness_check(locals()):
            assert _ar_verdicts(gold, f"x {page} y")[:2] == [True, True], (gold, page)
        with witness_check(locals()):
            assert _ar_verdicts(gold, page)[2], (gold, page)
    assert not _ar_verdicts(before + yeh + "\u200c" + after, before + yeh + after)[0]
    assert _ar_verdicts(before + yeh + "\u200c" + after, before + yeh + "\u200c" + after)[0]
    assert not _ar_verdicts(before + ayeh + "\u200c" + after, before + yeh + "\u200c" + after)[0]
    assert _ar_verdicts(ayeh + after, yeh + after)[0] and _ar_verdicts(yeh + after, ayeh + after)[0]
    assert _ar_verdicts(_AR_RIGHT[0] + akaf + after, _AR_RIGHT[0] + kaf + after)[0]


@given(
    _AR_LETTERS,
    _AR_LETTERS,
    st.sampled_from(["yeh-final", "yeh-alone", "kaf-final", "kaf-alone", "yeh-maksura", "neighbour"]),
)
def test_letters_that_draw_differently_stay_two_letters(before, after, kind):
    """Proposition: Same rendering, same verdict (from test_arabic_joining.py — visually distinct glyphs)."""
    yeh, ayeh, maks, kaf, akaf = "ی", "ي", "ى", "ک", "ك"
    pairs = {
        "yeh-final": (before + ayeh, before + yeh),
        "yeh-alone": (ayeh, yeh),
        "kaf-final": (before + akaf, before + kaf),
        "kaf-alone": (akaf, kaf),
        "yeh-maksura": (before + ayeh, before + maks),
        "neighbour": (
            before + ayeh + after,
            before + yeh + after[:-1] + ("ب" if after[-1] != "ب" else "ت"),
        ),
    }
    gold, page = pairs[kind]
    assert not text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>x {page} y</p>"))[0]
    assert not text_claims.present(schema.Present(schema.Text(page, 0)), views.html(f"<p>x {gold} y</p>"))[0]


def test_joining_types_follow_unicode_in_both_directions():
    """Proposition: Same rendering, same verdict (from test_arabic_joining.py — Unicode joining types)."""
    for arabic, persian, expected in [("يء", "یء", False), ("يݙ", "یݙ", True)]:
        for gold, page in ((arabic, persian), (persian, arabic)):
            with witness_check(locals()):
                assert _ar_verdicts(gold, page) == [expected] * 3


_PROP_FRAGMENTS = (
    "Alpha",
    "alpha",
    "ALPHA",
    "café",
    "cafe\u0301",
    "ſtar",
    "İstanbul",
    "x²",
    "x2",
    "a\u00a0b",
    "a b",
    "a--b",
    "a\u2013b",
    "a-b",
    "\u201cq\u201d",
    '"q"',
    "\u2192",
    "\u21d2",
    "->",
    "\u2611",
    "\u2713",
    "\u2612",
    "\u2610",
    "١٢٣",
    "123",
    "1,234.5",
    "1 234.5",
    "10 kg",
    "10kg",
    "ﬁne",
    "fine",
    "ｆｕｌｌ",
    "full",
    "a\u200bb",
    "ab",
    "Cuo\u00b4",
    "Cuo\u0301",
    "a...",
    "a\u2026",
    "x\u00b7y",
    "x.y",
    "I",
    "J",
)

_PROP_MATHS = ("$x_1$", "$xq1$", "$x^2$", "$x2$", "$x_{12}$", "$a_b$", "$ab$", "$x_1^2$")

_PROP_FRAGMENTS = _PROP_FRAGMENTS + _PROP_MATHS

_PROP_POINTS = ("Cased", "Words")


def _prop_gold(text):
    return chain.tokens_of_gold(text)


def _prop_page(text):
    return chain.tokens_of_output(f"<p>{esc(text)}</p>")


def _prop_equal(claim, page, point, k=0):
    """Whether the page text as a whole equals the claim text at `point` within `k` edits."""
    return chain.equal(_prop_gold(claim), _prop_page(page), point, k)


def _tags(name):
    return "".join(chr(0xE0000 + ord(c)) for c in name) + chr(0xE007F)


_BLACK_FLAG = "\U0001f3f4"

_UNICODE_ROWS = [
    # a character that draws nothing is dropped; the tag characters of a flag draw it
    ("ab", "a\u200bb", True),
    ("a\u200bb", "ab", True),
    ("ab", "a\U000f0000b", True),  # private use, planes 15 and 16
    ("ab", "a\uffffb", True),  # a noncharacter
    (f"x {_BLACK_FLAG}{_tags('gbeng')} y", f"x {_BLACK_FLAG}{_tags('gbeng')} y", True),
    (f"x {_BLACK_FLAG}{_tags('gbeng')} y", f"x {_BLACK_FLAG}{_tags('gbsct')} y", False),
    (f"x {_BLACK_FLAG} y", f"x {_BLACK_FLAG}{_tags('gbeng')} y", False),
    (f"x {_BLACK_FLAG}{_tags('gbeng')} y", f"x {_BLACK_FLAG} y", False),
]


@pytest.mark.parametrize("claim,page,found", _UNICODE_ROWS, ids=[str(i) for i in range(len(_UNICODE_ROWS))])
def test_a_character_that_draws_nothing_is_dropped_and_the_tags_of_a_flag_draw_it(claim, page, found):
    """Proposition: A joiner that draws something is part of its word; one that draws nothing is dropped (and
    every other character that draws nothing; the tag characters of an emoji tag sequence draw the flag)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


_NONCHARS_IN_BAND = (
    "\ufdd0\ufdd1\ufdd2\ufdd3\ufde0"  # the five characters the reader once used as its own marks
)

_NONCHAR_PAGES = [
    ("<p>m<sup>{x}2{x}</sup> and {x}x{x}</p>", ["m2 and x", "m and x", "m", "2", "x"]),
    ("<p>5{x} $x^2${x} is {x}small</p>", ["5 x^2 is small", "5 is small", "small", "5"]),
    ("<p>line {x}one{x}</p><p>{x}line two</p>", ["line one", "line two", "one line", "oneline"]),
    ("<p>a{x}<sup>{x}1{x}</sup>{x}b</p>", ["a1b", "ab", "a b", "1"]),
]


def test_a_noncharacter_anywhere_in_a_page_changes_no_verdict():
    """Proposition: A character that draws nothing is dropped (every noncharacter, the reader's own mark
    characters included: no page or claim can forge a superscript run, a soft break or a maths fill)."""
    for x in _NONCHARS_IN_BAND:
        for page, claims in _NONCHAR_PAGES:
            for k in (0, 1):
                for claim in claims:
                    want = text_claims.present(
                        schema.Present(schema.Text(claim, k)), views.html(page.format(x=""))
                    )[0]
                    got = text_claims.present(
                        schema.Present(schema.Text(claim, k)), views.html(page.format(x=x))
                    )[0]
                    with witness_check(locals()):
                        assert got is want, (claim, k, page, x, got, want)
        for claim, page in (
            ("m<sup>{x}2{x}</sup> and x", "<p>m<sup>2</sup> and x</p>"),
            ("wo{x}rd and 5{x}", "<p>word and 5</p>"),
        ):
            got = text_claims.present(schema.Present(schema.Text(claim.format(x=x), 0)), views.html(page))[0]
            want = text_claims.present(schema.Present(schema.Text(claim.format(x=""), 0)), views.html(page))[
                0
            ]
            with witness_check(locals()):
                assert got is want is True, (claim, x, got, want)


@pytest.mark.parametrize(
    "claim,page,case,found",
    [
        ("Stra\u00dfe", "STRASSE", False, True),  # full case folding at folded
        ("Stra\u00dfe", "strasse", False, True),
        ("STRASSE", "Stra\u00dfe", False, True),
        ("Stra\u00dfe", "Strasse", True, False),  # and ß stays apart from ss at cased
        ("\u1f80", "\u1f00\u03b9", False, True),  # iota subscript folds
        ("\u1c80", "\u0432", False, True),  # a historic Cyrillic letter folds
    ],
)
def test_folded_applies_full_unicode_case_folding_and_cased_keeps_sharp_s_apart(claim, page, case, found):
    """Proposition: Ordinary word case is ignored at folded and exact at cased (full case folding)."""
    got = text_claims.present(
        schema.Present(schema.Text(claim, 0, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]
    with witness_check(locals()):
        assert got is found, (claim, page, case, got, found)


@pytest.mark.parametrize(
    "claim,page,words,cased",
    [
        ("VIII", "\u2167", True, True),  # a Roman numeral glyph reads as its letters (num-roman)
        ("\u2167", "VIII", True, True),
        ("viii", "\u2177", True, True),
        ("XII", "\u216b", True, True),
        ("VIII", "\u2177", True, False),  # the case is the letters' case
        ("VII", "\u2167", False, False),
    ],
)
def test_a_roman_numeral_glyph_reads_as_its_letters(claim, page, words, cased):
    """Proposition: A Roman numeral glyph reads as its letters (the compatibility fold the one-class
    proposition names)."""
    with witness_check(locals()):
        assert _text_found(claim, page, 0, False) is words and _text_found(claim, page, 0, True) is cased


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("^", "\uff3e", True),
        ("\u2032\u2032\u2032", "\u2034", True),
        ("1", "\u2460", False),
    ],
)
def test_a_compatibility_character_is_its_decomposition_and_an_enclosed_form_stays(claim, page, found):
    """Proposition: A compatibility character is read as the characters of its Unicode decomposition (`＾`
    is `^`, `‴` is `′′′`); an enclosed form (`①`) is a symbol of its own."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "claim,page,found",
    [
        ("\U0001f44d\U0001f3fd", "\U0001f44d\U0001f3fd", True),
        ("\U0001f44d", "\U0001f44d\U0001f3fd", False),  # an emoji modifier stays in its cluster
        ("\U0001f3fd", "\U0001f44d\U0001f3fd", False),
        ("\u0e19\u0e49\u0e33", "\u0e19\u0e49\u0e4d\u0e32", True),  # Thai sara am: whole or split
        ("\u0eaa\u0eb3", "\u0eaa\u0ecd\u0eb2", True),  # Lao
        ("\u0e33", "\u0e19\u0e49\u0e33", False),  # and a cluster of its own
    ],
)
def test_an_emoji_modifier_and_a_sara_am_stay_in_their_cluster(claim, page, found):
    """Proposition: The Thai and Lao sara am is one letter however encoded (and, by UAX #29, an emoji modifier
    stays in its cluster): written whole or split, a sara am is one letter with its base."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, got, found)


@pytest.mark.parametrize(
    "claim,page,k,found",
    [
        ("\ud55c\uad6d\uc5b4 \ubb38\uc7a5", "\ud55c\uad6d\uc5b4 \ubb38\uc7a5", 0, True),
        ("\ud55c\uad6d\uc5b4 \ubb38\uc7a5", "\ud55c\uad6d\uc5b4\ubb38\uc7a5", 0, False),
        ("\ud55c\uad6d\uc5b4 \ubb38\uc7a5", "\ud55c\uad6d\uc5b4\ubb38\uc7a5", 1, True),
        ("\u4e00 \u3007", "\u4e00\u3007", 0, True),  # a spaceless script: the blank is free
        ("\u4e00 \u4e8c", "\u4e00\u4e8c", 0, True),
        ("\u3007", "\u4e00\u3007\u4e09", 0, True),  # 〇 is a Word of its own like 一
    ],
)
def test_hangul_is_spaced_like_latin_and_han_numerals_are_words(claim, page, k, found):
    """Proposition: Matching obeys the same propositions across every Unicode script (Hangul is spaced like
    Latin; a script that writes no blanks reads a blank between its clusters as free)."""
    got = text_claims.present(schema.Present(schema.Text(claim, k)), views.html(f"<p>{page}</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, page, k, got, found)


_SPACED_CASE_ROWS = [  # (claim, page, page with the spaced word's case changed)
    ("7A", "7 A", "7 a"),
    ("7a", "7 a", "7 A"),
    ("12KG", "12 kg", "12 KG"),
    ("12kg", "12 Kg", "12 kG"),
    ("pay 10 Now", "pay 10 now", "pay 10 NOW"),
    ("kg5", "KG 5", "kg 5"),
    ("A7", "a 7", "A 7"),
    ("KG5", "kg 5", "KG 5"),
    ("Ab7", "ab 7", "AB 7"),
]


@pytest.mark.parametrize("claim,page,changed", _SPACED_CASE_ROWS)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_changing_a_spaced_words_case_never_changes_a_words_verdict(claim, page, changed, k):
    """Proposition (A6, a spaced run is an ordinary word and its case folds at folded): the pages `7 A` and
    `7 a` are one page at folded, so one verdict against any claim, glued or spaced, beside a number or
    not."""
    with witness_check(locals()):
        assert _html_found(claim, f"<p>{page}</p>", k) == _html_found(claim, f"<p>{changed}</p>", k)


@pytest.mark.parametrize("word", ["\u00e97a", "e\u03017a", "a\u03017", "\u0643\u0650\u06277a"])
def test_a_word_that_starts_with_a_letter_and_a_combining_mark_before_digits_reads_and_matches_itself(word):
    """Proposition (a word of digits and letters holds its leading sign exact, reader.md): a letter written
    with a combining mark before the digits is no sign and no currency sign, so the word reads and is
    found as written (the leading currency sign check took the two-character cluster for a character and
    raised)."""
    with witness_check(locals()):
        assert _html_found(word, f"<p>{word}</p>", 0), word
        assert _html_found(word, f"<p>x {word} y</p>", 0), word


def _text_found(claim, page, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]


def test_a_boxs_state_is_its_class():
    """Proposition: A box glyph carries a state: every box or mark glyph of the reader equals another exactly
    when their classes are the same."""
    glyphs = {**CHECKBOX_KEY, "[x]": CHECKED_KEY, "[X]": CHECKED_KEY, "[ ]": UNCHECKED_KEY}
    assert set(glyphs.values()) == {CHECKED_KEY, UNCHECKED_KEY, TICK_KEY, CROSS_KEY}
    for point in _PROP_POINTS:
        eq = {(a, b): _prop_equal(a, b, point) for a in glyphs for b in glyphs}
        for (a, b), got in eq.items():
            with witness_check(locals()):
                assert got == (glyphs[a] == glyphs[b]), (
                    f'Proposition "A box\'s state is its class" broke at {point}: claim {a!r} page '
                    f"{b!r} read "
                    f"{got}, classes {glyphs[a]!r} and {glyphs[b]!r}"
                )
        for a, b in eq:
            if eq[a, b]:
                for c in glyphs:
                    if eq[b, c]:
                        with witness_check(locals()):
                            assert eq[a, c], (
                                f'Proposition "Exact equality is transitive" broke at {point}: '
                                f"{a!r} {b!r} {c!r}"
                            )


_CIRCLED_ROWS = [
    # (claim, page html, equal): a circle drawn around an option selects it (proposition: a box's state)
    ("\u2611 Yes", "<p>\u2610\u20dd Yes</p>", True),
    ("Yes \u2611", "<p>Yes\u20dd</p>", True),
    ("\u2611 Yes", "<p>\u2b55Yes\u2b55</p>", True),
    ("\u2611 Yes", "<p>\u25efYes\u25ef</p>", True),
    ("Yes \u2611", "<p>$\\circled{Yes}$</p>", True),
    ("Yes \u2611", "<p>$\\textcircled{Yes}$</p>", True),
    ("\u2610 Yes", "<p>\u2610\u20dd Yes</p>", False),
    ("\u2611 Yes", "<p>\u2610 Yes</p>", False),
    ("\u2611 Yes", "<p>Yes</p>", False),
    ("\u2611 Yes", "<p>\u2610 <b>Yes</b></p>", False),
    ("\u2611 Yes", "<p>\u2610 <em>Yes</em></p>", False),
]


@pytest.mark.parametrize("point", _PROP_POINTS)
@pytest.mark.parametrize("claim, html, want", _CIRCLED_ROWS)
def test_a_circle_drawn_around_an_option_selects_it(claim, html, want, point):
    """Proposition: A box's state is its class: a circle drawn around an option reads it as checked."""
    got = chain.equal(chain.tokens_of_gold(claim), chain.tokens_of_output(html), point, 0)
    assert got is want, (claim, html, point)




_SCRIPT_MARKS = sorted(SCRIPT_PUNCT.items())

_BETWEEN_LETTERS = ["a{}b", "x a{} b", "日{}本", "a{}", "a {} b", "a{}(b)"]

_BETWEEN_DIGITS = ["3{}4", "3{}456"]

_IDEOGRAPHIC_VARIANTS = [("。", "｡"), ("、", "､"), ("、", "﹑")]

_SCRIPT_PUNCT_POSITION_ROWS = [  # (claim, page, found at folded, found at cased), k = 0
    ("a.", "a\u3002", True, False),  # after a letter at the end
    ("a\u3002", "a.", True, False),
    ("a . b", "a \u3002 b", True, False),  # between blanks
    ("a.(b)", "a\u3002(b)", True, False),  # before a bracket
    ("a\u3002", "a\u3002", True, True),
]

_SCRIPT_PUNCT_CASES = [
    ("matrix", own, plain, frame, cased)
    for own, plain in _SCRIPT_MARKS
    for frame in _BETWEEN_LETTERS + _BETWEEN_DIGITS
    for cased in (False, True)
] + [("pos", claim, page, words, cased) for claim, page, words, cased in _SCRIPT_PUNCT_POSITION_ROWS]


@pytest.mark.parametrize("kind,a,b,c,cased", _SCRIPT_PUNCT_CASES)
def test_script_punctuation_equals_its_latin_counterpart_at_folded_and_differs_at_cased(kind, a, b, c, cased):
    """Proposition: Script punctuation equals its Latin counterpart at folded and differs at cased; between
    two digits it is part of the number and never folds."""
    if kind == "pos":
        claim, page, words = a, b, c
        with witness_check(locals()):
            assert _html_found(claim, f"<p>{page}</p>", 0, False) is words
            assert _html_found(claim, f"<p>{page}</p>", 0, True) is cased
        return

    own, plain, frame = a, b, c

    def found(claim, page):
        text = schema.Text(claim, 0, exact_case=cased)
        return text_claims.present(schema.Present(text), views.html(f"<p>{page}</p>"))[0]

    mine, latin = frame.format(own), frame.format(plain)
    folds = frame in _BETWEEN_LETTERS and not cased
    if plain == "|" and frame == "日{}本":
        # the reader drops a pipe between spaceless letters (a table's grid line): not this proposition
        return
    with witness_check(locals()):
        assert found(mine, mine)
        assert found(mine, latin) is folds
        assert found(latin, mine) is folds


@pytest.mark.parametrize("cased", [False, True])
@pytest.mark.parametrize("frame", _BETWEEN_LETTERS + _BETWEEN_DIGITS)
@pytest.mark.parametrize("mark,variant", _IDEOGRAPHIC_VARIANTS)
def test_the_half_width_and_small_ideographic_marks_are_the_ideographic_mark(mark, variant, frame, cased):
    """Proposition: Script punctuation equals its Latin counterpart at folded and differs at cased (the
    half-width and small forms are encoding variants of the ideographic mark: equal at both levels)."""

    def found(claim, page):
        text = schema.Text(claim, 0, exact_case=cased)
        return text_claims.present(schema.Present(text), views.html(f"<p>{page}</p>"))[0]

    with witness_check(locals()):
        assert found(frame.format(mark), frame.format(variant))
        assert found(frame.format(variant), frame.format(mark))


def test_a_joiner_that_draws_something_is_part_of_its_word_and_one_that_draws_nothing_is_dropped():
    def present(claim, html):
        return text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(html))[0]

    zwnj, zwj = "\u200c", "\u200d"
    drawn = [
        (f"می{zwnj}خواهم", "میخواهم"),
        (f"می{zwnj}روم", "میروم"),
        (f"क्{zwj}ष", "क्ष"),
        (f"👨{zwj}👩", "👨👩"),
    ]
    inert = [(f"a{zwj}b", "ab"), (f"a{zwnj}b", "ab")]
    law = 'Proposition "A joiner that draws something is part of its word; one that draws nothing is dropped"'
    for joined, bare in drawn:
        got = (present(joined, f"<p>{bare}</p>"), present(bare, f"<p>{joined}</p>"))
        with witness_check(locals()):
            assert got == (False, False), f"{law} broke: {joined!r} against {bare!r}, got {got}"
    for joined, bare in inert:
        got = (present(joined, f"<p>{bare}</p>"), present(bare, f"<p>{joined}</p>"))
        with witness_check(locals()):
            assert got == (True, True), f"{law} broke: {joined!r} against {bare!r}, got {got}"


def _html_found(claim, html, k=0, case=False):
    return text_claims.present(schema.Present(schema.Text(claim, k, exact_case=case)), views.html(html))[0]


_ARABIC_LETTERS = [
    chr(cp)
    for lo, hi in ((0x0620, 0x064A), (0x066E, 0x06D3), (0x06FA, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08C9))
    for cp in range(lo, hi + 1)
    if unicodedata.category(chr(cp)) == "Lo" and "ARABIC LETTER" in unicodedata.name(chr(cp), "")
]

_PERSIAN = {"\u06cc": ("\u064a", "\u0649"), "\u06a9": ("\u0643", None)}

_ARABIC_PROBES = ["\u064a", "\u0649", "\u0643", "\u0628"]  # yeh, alef maksura, kaf, beh

_JOINING_NEXT = "\u0628"  # a dual-joining letter, which joins what stands before it


@pytest.mark.parametrize("point", [False, True], ids=["Words", "Cased"])
@pytest.mark.parametrize("letter", _ARABIC_LETTERS, ids=lambda c: f"U+{ord(c):04X}")
def test_a_persian_yeh_or_keheh_is_the_arabic_letter_its_joining_form_shows(letter, point):
    """Proposition: A Persian yeh or keheh is the Arabic letter its joining form shows: wherever the next
    letter joins it the Persian yeh or keheh is the Arabic yeh or kaf, at the end of a word and alone the
    Persian yeh is the dotless Arabic yeh, and no other letter changes: over every Arabic letter, in every
    position (alone, start, middle, end) and with a joining or a non-joining letter after it."""

    def found(claim, page):
        arg = schema.Present(schema.Text(claim, 0, exact_case=point))
        return text_claims.present(arg, views.html(f"<p>{page}</p>"))[0]

    joined, final = _PERSIAN.get(letter, (letter, letter))
    positions = {  # position -> (page, the Arabic spelling it reads as)
        "alone": (letter, final or letter),
        "start": (letter + _JOINING_NEXT, joined + _JOINING_NEXT),
        "middle": (_JOINING_NEXT + letter + _JOINING_NEXT, _JOINING_NEXT + joined + _JOINING_NEXT),
        "end": (_JOINING_NEXT + letter, _JOINING_NEXT + (final or letter)),
        "before a stop": (letter + ".", (final or letter) + "."),
        "before a Latin letter": (letter + " a", (final or letter) + " a"),
    }
    for position, (page, reads_as) in positions.items():
        with witness_check(locals()):
            assert found(reads_as, page), (position, page)
            if letter not in _PERSIAN:  # no other letter changes: a different letter is not found
                for probe in _ARABIC_PROBES:
                    if probe != letter:
                        assert not found(page.replace(letter, probe, 1), page), (position, probe, page)
            else:  # the Arabic form its joining form does not show is not found
                shows = joined if joined in reads_as else (final or letter)
                wrong = (final or letter) if shows == joined else joined
                if wrong not in (shows, letter):
                    assert not found(page.replace(letter, wrong, 1), page), (position, page)


def _exception(c: str) -> bool:
    return (
        classes.compat_tag(c) == "<circle>"
        or c in classes.SARA_AM_WHOLE
        or classes.own_math_cell(c)
        or c in classes.SPACE_MARK_NFKC
    )


@pytest.mark.parametrize(
    "ch, plain",
    [
        ("\uff3e", "^"),
        ("\ufefc", "\u0644\u0627"),
        ("\u2034", "\u2032\u2032\u2032"),
        ("\u2167", "VIII"),
        ("\u03d0", "\u03b2"),
        ("\u03d6", "\u03c0"),
        ("\u03f1", "\u03c1"),
        ("\u03f0", "\u03ba"),
        ("\uff71", "\u30a2"),
        ("\u2025", ".."),
        ("\u337b", "\u5e73\u6210"),
        ("\u2474", "(1)"),
        ("\u32c0", "1\u6708"),
        (
            "\U0001ccd6",
            "A",
        ),  # OUTLINED LATIN CAPITAL LETTER A (Unicode 16): a later version follows the same proposition
    ],
)
def test_a_compatibility_character_is_its_decomposition(ch, plain):
    assert fold.nfkc(ch) == plain


@pytest.mark.parametrize("ch", ["\u2460", "\u24b6", "\u3251", "\u2776", "\u24ff"])
def test_an_enclosed_form_is_a_symbol_of_its_own(ch):
    assert fold.nfkc(ch) == ch


def test_every_compatibility_character_not_excepted_folds_to_its_decomposition():
    bad = []
    for cp in range(0x80, 0x110000):
        c = chr(cp)
        if not classes.compat_tag(c) or _exception(c) or classes.is_script_form(c):
            continue
        if fold.nfkc(c) != unicodedata.normalize("NFKC", c):
            bad.append(hex(cp))
    assert not bad, bad[:10]


# the characters a named family folds (quotes, middle dots, kept forms, enclosed forms, maths alphabets,
# script forms, whitespace and invisibles, joined letters, leader and box shapes): they have their own row
# in the fold, so the NFKC rule does not decide them
def _outside_named_families(c: str) -> bool:
    form = unicodedata.normalize("NFKC", c)
    return form != c and not fold.enclosed(c) and not fold.own_math_cell(c) and not fold.is_script_form(c)


def test_a_parenthesized_letter_folds_as_a_parenthesized_digit_does():
    for c in "\u249c\u24b5\u2474\u247c":
        assert chain.fold_text(c) == unicodedata.normalize("NFKC", c)


def test_three_consecutive_equals_signs_fold_to_three_equals_signs_not_a_blank():
    assert chain.fold_text("\u2a76") == "==="
    assert chain.fold_text("a\u2a76b") == "a===b"
    assert chain.fold_text("===") == "==="  # three equals signs are no leader: a leader is four or more
    assert chain.fold_text("a === b") == "a === b"
    assert chain.fold_text("a ==== b") == "a b"


def test_the_rial_sign_folds_as_its_expansion_does():
    assert chain.fold_text("\ufdfc") == chain.fold_text(unicodedata.normalize("NFKC", "\ufdfc"))


def _named_family(c: str) -> bool:
    """A character some named fold family lists: it folds by that family's rule, not by NFKC."""
    d = unicodedata.decomposition(c)
    return (
        d.split()[0] in ("<font>", "<super>", "<sub>", "<circle>")
        or fold.enclosed(c)
        or fold.own_math_cell(c)
        or fold.is_script_form(c)
        or c in fold.SPACE_MARK_NFKC
        or c in classes.SARA_AM_WHOLE
        or c == fold.HANGUL_ARAEA
    )


def test_a_compatibility_character_no_named_family_lists_folds_as_its_nfkc_form():
    wrong = []
    for cp in range(0x110000):
        c = chr(cp)
        form = unicodedata.normalize("NFKC", c)
        if form == c or not unicodedata.decomposition(c).startswith("<") or _named_family(c):
            continue
        want = chain.fold_text(form)
        if chain.fold_text(c) != want:
            wrong.append((hex(cp), unicodedata.name(c, ""), chain.fold_text(c), want))
    assert not wrong, wrong[:20]




def _order(before: str, after: str) -> T.Test:
    return T.test(
        "p1",
        {
            "id": "t1",
            "test_type": "order",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"before": {"text": before, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}},
            "settings": {},
        },
    )


def test_order_spans_that_differ_only_in_full_case_folding_are_one_text():
    found = lint.order_lint([_order("STRASSE", "straße")])
    assert found and found[0][1] == "before and after are the same text"


def test_one_order_span_inside_the_other_is_read_through_full_case_folding():
    assert lint.r_order_containment(_order("STRASSE", "Neue straße 5"), "s")
    assert lint.r_order_containment(_order("neue strasse 5", "STRASSE"), "s")


def test_an_absent_budget_counts_the_cells_of_the_folded_text():
    # `ß` folds to `ss`: two cells, so the budget of `ß` words is that of their `ss` spelling
    assert text_claims.absent_budget("straße " * 4) == text_claims.absent_budget("strasse " * 4)
    assert text_claims.absent_budget("ß" * 8) == text_claims.absent_budget("ss" * 8) == 4




def _heading_levels(*texts: str) -> T.Test:
    return T.test(
        "p1",
        {
            "id": "t1",
            "test_type": "heading_levels",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {
                "headings": [{"text": x, "max_diffs": 0} for x in texts],
                "depths": {"value": [0, 1]},
            },
            "settings": {},
        },
    )


def test_heading_levels_headings_that_fold_alike_at_folded_are_not_distinct():
    for pair in (("alpha", "Alpha"), ("STRASSE", "straße")):
        with pytest.raises(ValueError, match="distinct"):
            _heading_levels(*pair)
    _heading_levels("Straße", "Strasse 2")


N = 26
# a directory of gold page JSON files, when the run has one; without it the gold claims are skipped
GOLD = os.environ.get("OPB_GOLD_DIR", "")


def _base(c: str) -> bool:
    """A base letter a rename may land on: no decomposition, no mark, and not a look-alike of a Latin letter.
    A Greek or Cyrillic look-alike folds to its Latin twin inside a quantity or code token (laws.md, `А1`
    is `A1`), so a Latin row renamed onto it is not the same row: a script fact the proposition names."""
    plain = not unicodedata.decomposition(c) and not unicodedata.combining(c)
    return plain and c not in classes.CODE_LOOKALIKES


def cased_pairs(script: str) -> list[tuple[str, str]]:
    out = []
    for cp in range(0x110000):
        c = chr(cp)
        if unicodedata.category(c) == "Lu" and regex.match(rf"\p{{Script={script}}}", c) and _base(c):
            low = ucd.lower(c)
            if len(low) == 1 and low != c and ucd.upper(low) == c and _base(low):
                out.append((c, low))
    return out[:N]


def uncased_letters(script: str) -> list[str]:
    return [
        c
        for c in map(chr, range(0x110000))
        if unicodedata.category(c) == "Lo" and regex.match(rf"\p{{Script={script}}}", c) and _base(c)
    ][:N]


def ideographs() -> list[str]:
    return [c for c in map(chr, range(0x4E00, 0xA000)) if regex.match(r"\p{Ideographic}", c)][:N]


CASED = {s: cased_pairs(s) for s in ("Latin", "Greek", "Cyrillic", "Armenian", "Georgian")}
UNCASED = {s: uncased_letters(s) for s in ("Arabic", "Hebrew", "Devanagari")}
# Hangul syllables, spread over the block (its first 26 share one consonant): a spaced, uncased script
UNCASED["Hangul"] = [
    c
    for c in map(chr, range(0xAC00, 0xD7A4, 431))
    if regex.match(r"\p{Script=Hangul}", c) and unicodedata.category(c) == "Lo"
][:N]
PHRASE = {s: uncased_letters(s) for s in ("Thai", "Lao", "Khmer")}
CHARACTER = {"Han": ideographs(), "Hiragana": uncased_letters("Hiragana")}
# the Latin source letters: the ASCII ones, so the pairs of the first 26 are a-z
LATIN_LOWER = [low for _, low in CASED["Latin"]]
LATIN_UPPER = [up for up, _ in CASED["Latin"]]

WORDS = ["cat", "concatenate", "total", "dog", "banana", "tea", "table", "rain", "stone", "zebra"]


def rows(claims: list[str], rng: random.Random):
    """(claim, page, k, case): the claim and page variants over lower-case Latin words."""
    out = []
    for claim in claims:
        w = claim.split()
        out += [(claim, claim, 0, False), (claim, f"{claim} {rng.choice(WORDS)}", 0, False)]
        out += [(claim, f"{rng.choice(WORDS)} {claim} {rng.choice(WORDS)}", 0, True)]
        out += [(claim, claim + rng.choice("abt"), 0, False), (claim, rng.choice("abt") + claim, 0, False)]
        out += [(claim, claim.replace(claim[len(claim) // 2], "", 1), k, False) for k in (0, 1)]
        out += [(claim, claim[:-1] + rng.choice("xyz"), k, c) for k in (0, 1, 2) for c in (False, True)]
        out += [(claim, f"{claim[0]} {claim[1:]}", 0, False)]
        out += [(claim, " ".join(reversed(w)), 1, False)] if len(w) > 1 else []
        out += [(claim, claim.upper(), 0, False), (claim, claim.upper(), 0, True)]
        out += [(claim, claim.capitalize(), 0, True), (claim, f"{claim}, {claim}", 0, True)]
    return out


def gold_claims(limit: int = 40) -> list[str]:
    out = []
    for name in sorted(os.listdir(GOLD) if os.path.isdir(GOLD) else []):
        try:
            tests = json.load(open(f"{GOLD}/{name}", encoding="utf-8")).get("tests") or []
        except Exception:
            continue
        for t in tests:
            text = (((t.get("args") or {}).get("content") or {}).get("text")) if isinstance(t, dict) else None
            if (
                text
                and text.isascii()
                and all(ch.isalpha() or ch == " " for ch in text)
                and 3 < len(text) < 40
            ):
                out.append(text.lower())
        if len(out) >= limit:
            break
    return out[:limit]


def found(claim: str, page: str, k: int, case: bool) -> bool:
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]


def renamer(src: list[str], dst: list[str]):
    table = dict(zip(src, dst, strict=False))
    return lambda s: "".join(table.get(ch, ch) for ch in s)


def check(rename_lower, rename_upper, claims, seed):
    rng = random.Random(seed)
    bad = []
    for claim, page, k, case in rows(claims, rng):
        # the rename maps lower and upper source letters; a lower-case-only target gets lower-case rows
        def tr(s):
            return rename_upper(rename_lower(s)) if rename_upper else rename_lower(s)

        want = found(claim, page, k, case)
        got = found(tr(claim), tr(page), k, case)
        if want != got:
            bad.append((claim, page, k, case, "Latin", want, "target", tr(claim), tr(page), got))
    return bad


CLAIMS = ["cat", "total", "table rain", "stone", "banana tea", "zebra"]


@settings(derandomize=True, max_examples=25)
@given(seed=st.integers(min_value=0, max_value=100))
@example(seed=1)
@pytest.mark.parametrize("script", ["Greek", "Cyrillic", "Armenian", "Georgian"])
def test_renaming_cased_spaced_letters_keeps_the_verdict(script, seed):
    lower = renamer(LATIN_LOWER, [low for _, low in CASED[script]])
    upper = renamer(LATIN_UPPER, [up for up, _ in CASED[script]])
    bad = check(lower, upper, CLAIMS + gold_claims(), seed)
    assert not bad, f"{len(bad)} rows differ, e.g. {bad[:3]}"


@settings(derandomize=True, max_examples=25)
@given(seed=st.integers(min_value=0, max_value=100))
@example(seed=2)
@pytest.mark.parametrize("script", ["Arabic", "Hebrew", "Devanagari", "Hangul"])
def test_renaming_uncased_spaced_letters_keeps_the_verdict(script, seed):
    lower = renamer(LATIN_LOWER, UNCASED[script])
    # an uncased script has no case: the upper-case and capitalised variants are not renamed rows
    rng = random.Random(seed)
    bad = []
    for claim, page, k, case in rows(CLAIMS + gold_claims(), rng):
        if page != page.lower() or claim.capitalize() == page:
            continue
        want = found(claim, page, k, case)
        got = found(lower(claim), lower(page), k, case)
        if want != got:
            bad.append((claim, page, k, case, want, lower(claim), lower(page), got))
    assert not bad, f"{len(bad)} rows differ, e.g. {bad[:3]}"


def unspaced_rows(src: list[str], rng: random.Random):
    """Rows over a script that writes no blanks between words: the units are runs of the letters."""
    out = []
    for _ in range(40):
        a = "".join(rng.choice(src[:12]) for _ in range(rng.randint(2, 4)))
        b = "".join(rng.choice(src[12:]) for _ in range(rng.randint(2, 3)))
        c = rng.choice(src)
        out += [
            (a, a + b, 0),
            (a, b + a + c, 0),
            (a, a[:-1] + c, 1),
            (a + b, a + " " + b, 0),
            (a + b, a + c + b, 1),
        ]
        out += [(a, a[:-1], 0), (a, a[:-1], 1), (a + " " + b, a + b, 0), (a + b, a + " " + b, 1)]
    return out


@settings(derandomize=True, max_examples=25)
@given(seed=st.integers(min_value=0, max_value=100))
@example(seed=3)
@pytest.mark.parametrize(
    "family, base, target",
    [("phrase", "Thai", "Lao"), ("phrase", "Thai", "Khmer"), ("character", "Han", "Hiragana")],
)
def test_renaming_unspaced_letters_keeps_the_verdict(family, base, target, seed):
    pool = PHRASE if family == "phrase" else CHARACTER
    src, dst = pool[base], pool[target]
    to = renamer(src, dst)
    bad = []
    for claim, page, k in unspaced_rows(src, random.Random(seed)):
        for case in (False, True):
            want = found(claim, page, k, case)
            got = found(to(claim), to(page), k, case)
            if want != got:
                bad.append((claim, page, k, case, want, to(claim), to(page), got))
    assert not bad, f"{len(bad)} rows differ, e.g. {bad[:3]}"


def test_every_letter_inventory_is_full():
    """A rename onto an empty inventory is no rename: each script has N letters."""
    for family in (CASED, UNCASED, PHRASE, CHARACTER):
        for script, letters in family.items():
            assert len(letters) == N, (script, len(letters))


KINDS = ("present.text", "absent", "order", "repeat.text", "ops.match")
TAG = re.compile(r"(</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>|&[#\w]+;)")
EXAMPLES = os.path.join(os.path.dirname(__file__), "examples")

# script -> (lower letters, upper letters or None)
INVENTORY: dict[str, tuple[list[str], list[str] | None]] = {}
for name, pairs in CASED.items():
    INVENTORY[name] = ([low for _, low in pairs], [up for up, _ in pairs])
for name, letters in {**UNCASED, **PHRASE, **CHARACTER}.items():
    INVENTORY[name] = (letters, None)

FAMILIES = [
    ["Latin", "Greek", "Cyrillic", "Armenian", "Georgian"],
    ["Arabic", "Hebrew", "Devanagari", "Hangul"],
    ["Thai", "Lao", "Khmer"],
    ["Han", "Hiragana"],
]


def _table(src: str, dst: str) -> dict[str, str]:
    (sl, su), (dl, du) = INVENTORY[src], INVENTORY[dst]
    table = dict(zip(sl, dl, strict=False))
    if su and du:
        table.update(zip(su, du, strict=False))
    elif su and not du:
        table.update(
            zip(su, dl, strict=False)
        )  # (capitals have no counterpart: rows with capitals are skipped)
    return table


def _letters_ok(text: str, table: dict[str, str]) -> bool:
    return all(not ch.isalpha() or ch in table for ch in text)


def _texts(case) -> list[str]:
    claim = case["claim"]
    out = [claim] if isinstance(claim, str) else [c for c in claim[:2] if isinstance(c, str)]
    return out + [case["html"]]


INLINE = re.compile(r"</?(?:sup|sub|b|i|em|strong|span|a|u|s|mark|small|code)\b[^<>]*>", re.IGNORECASE)


def _plain(html: str) -> str:
    """The text as a reader sees it run together: inline tags vanish (`x<sup>2</sup>` is `x2`), any other tag
    is a break."""
    return TAG.sub(lambda m: "" if INLINE.fullmatch(m.group()) else " ", html)


def _glued_notation(case) -> frozenset[str]:
    """The notation letters of a row: those glued to a digit, in the claim or in the page."""
    found = set()
    for text in _texts(case):
        plain = _plain(text)
        for i, ch in enumerate(plain):
            after = (
                plain[i + 1 :].lstrip("-\u2212+")[:1]
                if plain[i + 1 : i + 2] in ("-", "\u2212", "+")
                else plain[i + 1 : i + 2]
            )
            if ch in NOTATION and ((i > 0 and plain[i - 1].isdigit()) or after.isdigit()):
                found.add(ch)
    return frozenset(found)


def _rename_html(html: str, table: dict[str, str]) -> str:
    return "".join(p if TAG.fullmatch(p) else "".join(table.get(ch, ch) for ch in p) for p in TAG.split(html))


def _rename_claim(claim, table):
    """A claim is text, and may hold markup (`Name <sup>‡</sup>`): its tags stay; parameters (`gaps`) stay."""
    if isinstance(claim, str):
        return _rename_html(claim, table)
    return [_rename_html(c, table) if i < 2 and isinstance(c, str) else c for i, c in enumerate(claim)]


def _cases():
    out = []
    for path in sorted(glob.glob(os.path.join(EXAMPLES, "*.json"))):
        import json

        with open(path, encoding="utf-8") as f:
            for name, case in json.load(f).items():
                if case.get("kind") in KINDS and "html" in case and "claim" in case and "expect" in case:
                    out.append((os.path.basename(path) + "::" + name, case))
    return out


CASES = _cases()


def _compat_letters(case) -> bool:
    """A compatibility character that decomposes into letters (`℃`, `㎏`) is not a letter of a script: it
    cannot be renamed by a letter map, so its row is not a renaming row."""
    return any(
        unicodedata.decomposition(ch).startswith("<")
        and any(c.isalpha() for c in unicodedata.normalize("NFKC", ch))
        for t in _texts(case)
        for ch in re.sub(TAG, "", t)
        if not ch.isascii()
    )


def _not_plain(case) -> bool:
    """A row with maths, a backslash, or a `<` that is no tag: its letters are not all prose."""
    texts = _texts(case)
    return any("$" in t or "\\" in t for t in texts) or "<" in re.sub(TAG, "", case["html"])


# The letters that are notation beside a digit, read from the reader's own sets: the multiplication letters
# (docs/scoring/chain.md, classes.TIMES_LETTERS) and the exponent marker (`1E5`). Every other letter,
# units included, is renamed even next to a digit: the glued-letter proposition (laws.md) is
# script-general.
NOTATION = frozenset(classes.TIMES_LETTERS + classes.EXPONENT_MARKERS)


def _verdict(case) -> bool | None:
    """The verdict of the row itself (its expectation is not consulted)."""
    try:
        return check_witness("row", dict(case, expect=True), CountingScorer()) is None
    except Exception:
        return None


def _renamed(case, table):
    table = {k: v for k, v in table.items() if k not in _glued_notation(case)}
    return dict(case, claim=_rename_claim(case["claim"], table), html=_rename_html(case["html"], table))


def renamings(src: str, dst: str):
    """(name, row in src, row in dst) for every renamable Latin row."""
    to_src, to_dst = _table("Latin", src), _table("Latin", dst)
    latin = INVENTORY["Latin"][0] + INVENTORY["Latin"][1]
    for name, case in CASES:
        texts = _texts(case)
        if _not_plain(case) or _compat_letters(case):
            continue
        if not all(_letters_ok(re.sub(TAG, "", t), dict.fromkeys(latin)) for t in texts):
            continue
        if any(not INVENTORY[x][1] for x in (src, dst)) and any(
            ch.isupper() for t in texts for ch in re.sub(TAG, "", t)
        ):
            continue  # an uncased script has no capitals
        yield name, _renamed(case, to_src), _renamed(case, to_dst)


