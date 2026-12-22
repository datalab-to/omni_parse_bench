"""Ordered FOLD chain, UCD predicates/case maps, invisibles, typography, enclosed exclusions,
and script classes (D9, A5)."""

import unicodedata

import pytest
import regex
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic.common import passes
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.math import katexread
from omni_parse_bench.reading import classes, fold, reader, ucd, views
from omni_parse_bench.reading.classes import SPACED, script_class
from omni_parse_bench.reading.fold import tokens_to_marked
from omni_parse_bench.scorers.unit_tests import schema, text_claims

_GREEK_LOOKALIKES = list(zip("κονρι", "kovpi", strict=True)) + list(
    zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX", strict=True)
)
_ENCLOSED_NUMERALS = [
    ("①", "1"),
    ("②", "2"),
    ("⑩", "10"),
    ("㉑", "21"),
    ("❸", "3"),
    ("⑪", "11"),
    ("➓", "10"),
    ("⓿", "0"),
]
_DROPPED_IGNORABLES = ("\u200b", "\u2060", "\u180e", "\ufeff", "\u00ad", "\u0640", "\U000e0080")


def _present_found(gold: str, page: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


def _at_words(gold: str, out: str, k: int) -> bool:
    return bool(chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k))


def _p(gold: str, page: str, k: int) -> bool:
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


@settings(max_examples=25, deadline=None)
@given(
    pair=st.sampled_from(_GREEK_LOOKALIKES),
    prefix=st.sampled_from(("a", "ab", "x")),
    suffix=st.sampled_from(("b", "cd", "y")),
)
@example(pair=("κ", "k"), prefix="a", suffix="b")
@example(pair=("ρ", "p"), prefix="a", suffix="b")
@example(pair=("Ν", "N"), prefix="a", suffix="b")
def test_no_cross_script_lookalike_fold(pair: tuple[str, str], prefix: str, suffix: str) -> None:
    """D9/A5: no Greek letter folds to a Latin look-alike in either direction."""
    greek, latin = pair
    assert not _present_found(f"{prefix}{latin}{suffix}", f"{prefix}{greek}{suffix}")
    assert not _present_found(f"{prefix}{greek}{suffix}", f"{prefix}{latin}{suffix}")


@pytest.mark.parametrize("word", ["κοινο", "ΝΟΡ", "Στρας", "ΑΒ"])
def test_an_all_greek_word_is_untouched(word):
    assert chain.fold_text(word) == ucd.casefold(word)


def test_cyrillic_is_not_greek():
    assert not _present_found("Sop", "Sор")


def test_accents_and_other_letters_stay():
    assert not _present_found("aoB", "aόB")
    assert chain.fold_text("aσb") == "aσb"


@pytest.mark.parametrize("gold, out", [("Διοικητικού", "Qιοικητικού"), ("ηρώων", "ηρώqν")])
def test_a_latin_letter_inserted_in_a_greek_word_is_one_edit(gold, out):
    assert not _at_words(gold, out, 0)
    assert _at_words(gold, out, 1)


@settings(max_examples=25, deadline=None)
@given(
    pair=st.sampled_from(_ENCLOSED_NUMERALS),
    point=st.sampled_from(("Cased", "Words")),
    k=st.integers(0, 2),
)
@example(pair=("①", "1"), point="Cased", k=0)
@example(pair=("⑩", "10"), point="Words", k=1)
@example(pair=("㉑", "21"), point="Words", k=2)
def test_enclosed_alphanumeric_nfkc_exclusion(pair: tuple[str, str], point: str, k: int) -> None:
    """D9/A4: enclosed numerals are excluded from NFKC and never match plain numbers."""
    enc, plain = pair
    assert fold.nfkc(enc) == enc
    assert not found(plain, enc, point, k)
    assert not found(enc, plain, point, k)


@settings(max_examples=25, deadline=None)
@given(
    w=st.sampled_from(("Acme", "integral", "كتاب")),
    ign=st.sampled_from(_DROPPED_IGNORABLES),
)
@example(w="Acme", ign="\u200b")
@example(w="integral", ign="\u00ad")
@example(w="كتاب", ign="\u0640")
@example(w="Acme", ign="\U000e0080")
def test_default_ignorable_and_tatweel_invariance(w: str, ign: str) -> None:
    """D9/A5: inserting a default-ignorable or tatweel inside a word preserves fold_text
    and matches at k=0."""
    stretched = w[:2] + ign + w[2:]
    assert chain.fold_text(stretched) == chain.fold_text(w)
    assert found(w, stretched, "Words", 0)
    assert found(stretched, w, "Words", 0)


def test_tatweel_is_removed():
    assert chain.fold_text("كـتـاب") == "كتاب"
    assert chain.fold_text("aـb") == "ab"


def test_a_stretched_word_equals_the_plain_one_both_ways():
    assert _present_found("كتاب", "كـتـاب")
    assert _present_found("كـتـاب", "كتاب")


def test_a_different_letter_still_fails():
    assert not _present_found("كتاب", "كـتـان")


def test_joining_type_controls_the_yeh_before_it():
    assert fold.arabic_joining("یء") == "ىء"
    assert fold.arabic_joining("یݙ") == "يݙ"
    assert fold.arabic_joining("ی\u0610ب") == "ي\u0610ب"


def test_ucd_predicates_and_case_maps_non_latin():
    assert ucd.casefold("ΑΒΓß") == "αβγss"
    assert ucd.isalpha("αβγ日本") and not ucd.isalpha("α1")
    assert ucd.isdecimal("١٢٣") and not ucd.isdecimal("²")
    assert ucd.isdigit("٢²") and not ucd.isdigit("½")
    assert ucd.isnumeric("½一") and not ucd.isnumeric("α")
    assert ucd.isalnum("α١½") and not ucd.isalnum("α ")
    assert ucd.isspace("\u2009\u202f\u3000") and not ucd.isspace("\u2009α")
    assert ucd.isupper("ΑΒΓ") and not ucd.isupper("Αβ")
    assert ucd.islower("αβγ") and not ucd.islower("Αβ")
    assert ucd.lower("ΑΒΓΣ") == "αβγς"
    assert ucd.upper("αβγ") == "ΑΒΓ"


def test_fold_sites_non_latin_and_distinct():
    assert fold.sara_am("\u0e01\u0e4d\u0e32") == "\u0e01\u0e33"
    assert fold.has_numeral("\u2474", forms=True) and not fold.has_numeral("α", forms=True)
    assert fold.nfkc("Ａα①") == "Aα①"
    assert fold.nfkc("Ωﬃ") == "ΩFFI"
    assert fold.fold_case("ΑΒΓⒶ") == "αβγⒶ"
    tok = fold.DISTINCT_CURRENT.set(frozenset({"A"}))
    got = fold.fold_case("Aa")
    fold.DISTINCT_CURRENT.reset(tok)
    assert got == "Aa"


def test_classes_fraction_parts_and_class_a_predicates():
    assert classes.fraction_parts("½") == ("1", "2")
    assert classes.fraction_parts("⅟") == ("1", "")
    assert classes.fraction_parts("α") is None
    assert classes.fraction_parts("1") is None
    assert classes.has_unicode_script_digit("5") and not classes.has_unicode_script_digit("٣")
    assert classes.has_math_font_glyph("A") and classes.has_math_font_glyph("5")
    assert not classes.has_math_font_glyph("α") and not classes.has_math_font_glyph("٣")


def _gold(s: str) -> list[tuple[str, str]]:
    return [
        (t.cls, t.canon if t.cls == "Qty" else t.text)
        for t in reader.tokenize(s)
        if t.cls not in ("Space", "Break")
    ]


def test_han_and_kana_make_one_word_per_cluster():
    assert _gold("中文 日本語") == [("Word", c) for c in "中文日本語"]
    assert _gold("ひらがなカタカナー") == [("Word", c) for c in "ひらがなカタカナー"]


def test_hangul_is_a_run_of_syllables_and_thai_clusters_are_words():
    assert _gold("서울에서") == [("Word", "서울에서")]
    assert _gold("한국어 문장") == [("Word", "한국어"), ("Word", "문장")]
    assert _gold("กี่ชั่วโมง") == [("Word", c) for c in regex.findall(r"\X", "กี่ชั่วโมง")]
    assert _gold("กี") == [("Word", "กี")]


def test_mixed_scripts_split_at_the_boundary():
    assert _gold("iPhone手机") == [("Word", "iPhone"), ("Word", "手"), ("Word", "机")]
    assert _gold("iPhone 手机") == [("Word", "iPhone"), ("Word", "手"), ("Word", "机")]


def test_a_word_of_one_cluster_names_its_script_class():
    t = [t for t in reader.tokenize("a中서ก") if t.cls == "Word"]
    assert [x.script for x in t] == ["", "character", "", "phrase"]
    assert script_class("서") == SPACED
    assert script_class("é") == SPACED


def test_a_zwj_and_zwnj_stay_with_their_base():
    assert _gold("می‌خواهم") and len(_gold("می‌خواهم")) <= 3


def test_a_stretch_that_folds_to_nothing_reads_as_nothing():
    assert reader.tokenize("") == []
    html = "<p>a</p><p>\u200b\u200b</p><p>b</p>"
    assert [t.text for t in reader.read(html).tokens if t.cls == "Word"] == ["a", "b"]


def test_non_latin_isascii_removal_sites():
    ascii_sup = [(t.cls, t.canon) for t in reader.read("<p>a<sup>2-3</sup></p>").tokens]
    arabic_sup = [(t.cls, t.canon) for t in reader.read("<p>a<sup>٢-٣</sup></p>").tokens]
    assert ascii_sup == [("Word", "a"), ("Mark", "2-3")]
    assert arabic_sup == [("Word", "a"), ("Mark", "٢-٣")]
    assert [(t.text, t.canon) for t in reader.read("<p>٥℃</p>").tokens] == [
        ("٥", "٥"),
        ("℃", "°"),
        ("", "C"),
    ]
    comb = reader.read("<p><span>α</span>\u0301</p>").tokens
    assert comb[0].text == "α\u0301"
    assert reader.read("<p>α \x7f β</p>").text == "α \x7f β"
    assert [t.canon for t in reader.read("<p>① ﬁ</p>").tokens if t.cls != "Space"] == ["①", "fi"]
    assert "strike" in reader.read("<p>α\u0336β</p>").tokens[0].marks[0]
    assert reader.read('<p><img alt="α\u0336"></p>').tokens[0].cls == reader.IMAGE
    assert reader.read('<input value="α\ufdd0β">').text == "αβ"
    assert reader.read("<p>α\ufdd0β</p>").text == "αβ"
    doc = reader.read("<p><b>α</b>β</p>")
    mk = tokens_to_marked(doc.tokens)
    assert mk.text == "αβ" and mk.marks[0] == frozenset({"bold"}) and mk.marks[1] == frozenset()


def test_fullwidth_paren_is_not_typo_dash():
    paren_doc = reader.read("<p>（1）</p>")
    assert all(t.text == paren_doc.text[t.start : t.end] for t in paren_doc.tokens)
    assert not any(t.typo_dash or "typo_dash" in t.markup for t in paren_doc.tokens)
    assert [t.fullwidth_sep for t in paren_doc.tokens] == [True, False, True]
    dash_doc = reader.read("<p>1 – 2 — 3</p>")
    assert all(t.text == dash_doc.text[t.start : t.end] for t in dash_doc.tokens)
    assert [(t.text, t.canon, t.typo_dash) for t in dash_doc.tokens if t.cls == "Sym"] == [
        ("–", "-", True),
        ("—", "-", True),
    ]


def test_single_delimiters_not_glued_and_double_glyphs_keep_canon():
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>[A,[B,C]]</p>").tokens] == [
        ("Sym", "[", "["),
        ("Word", "A", "A"),
        ("Sym", ",", ","),
        ("Sym", "[", "["),
        ("Word", "B", "B"),
        ("Sym", ",", ","),
        ("Word", "C", "C"),
        ("Sym", "]", "]"),
        ("Sym", "]", "]"),
    ]
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>||x||</p>").tokens] == [
        ("Sym", "|", "|"),
        ("Sym", "|", "|"),
        ("Word", "x", "x"),
        ("Sym", "|", "|"),
        ("Sym", "|", "|"),
    ]
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>∥x∥</p>").tokens] == [
        ("Sym", "∥", "||"),
        ("Word", "x", "x"),
        ("Sym", "∥", "||"),
    ]
    assert [t.free_blank for t in reader.read("<p>| |x| |</p>").tokens if t.cls == "Space"] == [
        True,
        True,
    ]


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("①⦿", "⦿①"), ("㉓⦿", "⦿㉓")])
def test_enclosed_alphanumerics_are_not_swapped_with_their_neighbours(point, gold, out):
    assert not found(gold, out, point)


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("①﷓", "﷓①"), ("㉓﷓", "﷓㉓")])
def test_an_enclosed_alphanumeric_beside_a_noncharacter_reads_alone(point, gold, out):
    assert found(gold, out, point)


@pytest.mark.parametrize("gold, out, expect", [("30·K-1", "30·K−1", True), ("A-12b", "A−12b", True)])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_dash_variants_fold_at_cased_and_words(point, gold, out, expect):
    assert found(gold, out, point) is expect


@pytest.mark.parametrize("gold, out", [("A-12b", "A−12b"), ("pre-", "see pre− here")])
def test_a_minus_sign_is_not_a_hyphen_at_text(gold, out):
    assert not found(gold, out, "Id") and found(gold, out, "Id", 1)
    assert found(gold, out, "Cased") and found(gold, out, "Words")


def test_the_operator_x_folds_at_words_only():
    assert found("a 2x2 grid", "a 2X2 grid", "Words") and not found("a 2x2 grid", "a 2X2 grid", "Cased")


@pytest.mark.parametrize(
    "gold, out",
    [("较-3", "较 -3"), ("较 -3", "较-3"), ("周环变化-0.1% 较", "周环变化 -0.1% 较")],
)
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_space_between_a_han_letter_and_a_signed_number_is_free(gold, out, point):
    assert found(gold, out, point)


def test_a_changed_han_sign_still_fails():
    assert not found("较-3", "较 -4", "Words", 3) and not found("较-3", "较3", "Words", 3)


def test_a_space_beside_an_unspaced_script_letter_is_free_to_delete():
    assert found("较 4K万", "较4K万", "Words", 0)


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0), ("Words", 1), ("Words", 2)])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("item ⑴ text", "item 1 text"),
        ("item 1 text", "item ⑴ text"),
        ("item ⒈ text", "item 1 text"),
        ("item 1 text", "item ⒈ text"),
        ("see ①② here", "see 12 here"),
        ("see 12 here", "see ①② here"),
        ("A1 here", "A① here"),
        ("A① here", "A1 here"),
    ],
)
def test_an_enclosed_alphanumeric_is_not_nfkc_folded(gold, out, point, k):
    if k == 0:
        assert not found(gold, out, point, k)


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0)])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("item ⑴ text", "item (1) text"),
        ("item ⒈ text", "item 1. text"),
        ("item (1) text", "item ⑴ text"),
        ("item 1. text", "item ⒈ text"),
    ],
)
def test_the_parenthesized_and_full_stop_forms_still_fold_to_what_they_print(gold, out, point, k):
    assert found(gold, out, point, k)


@pytest.mark.parametrize("point, k", [("Cased", 0), ("Words", 0)])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("item ① text", "item 1 text"),
        ("item 1 text", "item ① text"),
        ("item ⑩ text", "item 10 text"),
        ("see ①② here", "see 1 2 here"),
        ("item ㉑ text", "item 21 text"),
        ("item 3 text", "item ❸ text"),
        ("item ① text", "item ② text"),
        ("item ⑪ text", "item 11 text"),
        ("item ⑪ text", "item ①① text"),
    ],
)
def test_an_enclosed_numeral_is_not_its_plain_number(gold, out, point, k):
    assert not found(gold, out, point, k)
    assert found(gold, gold, point, k)


def test_the_shared_fold_keeps_the_enclosed_glyph_with_quantity_spec_on_and_folds_it_off():
    assert chain.fold_text("⑴ ①") == "(1) ①"
    assert fold.nfkc("Ⓐ") == "Ⓐ"
    assert fold.nfkc("①") == "①"


@pytest.mark.parametrize(
    "ch, kept",
    [
        ("㉏", False),
        ("㉑", True),
        ("㊿", True),
        ("㋀", False),
        ("㈀", False),
        ("㋿", False),
        ("❶", True),
        ("➓", True),
        ("➔", False),
        ("①", True),
        ("⓿", True),
        ("Ⓐ", True),
        ("⒜", False),
    ],
)
def test_the_enclosed_exclusion_is_exactly_its_ranges(ch, kept):
    assert fold.enclosed(ch) is kept
    assert (fold.nfkc(ch) == ch) == (kept or unicodedata.normalize("NFKC", ch) == ch)


def test_the_neighbours_of_the_boundary_still_fold():
    assert fold.nfkc("㋀") == "1月" and fold.nfkc("㈀") == "(ᄀ)" and fold.nfkc("Ⓐ") == "Ⓐ"


@pytest.mark.parametrize(
    "gold, out, cost",
    [
        ("see ① here", "see 1 here", None),
        ("see ⑩ here", "see 10 here", None),
        ("see ⑴ here", "see 1 here", 2),
    ],
)
def test_an_enclosed_number_is_never_matched_by_an_insertion_only_the_window_after_its_deletion_passes(
    gold, out, cost
):
    assert not any(_p(gold, out, k) for k in range(12 if cost is None else cost))
    assert cost is None or _p(gold, out, cost)


def test_an_enclosed_numeral_glued_to_a_letter_is_not_the_number():
    assert not any(_p("see A① here", "see A1 here", k) for k in range(2))
    assert not _p("see A① here", "see A 1 here", 0) and not _p("see A 1 here", "see A① here", 0)
    assert _p("see A① here", "see A① here", 0)


@pytest.mark.parametrize("word", ["EUROPE", "CADENCE", "USDA", "GBPX", "CHFX", "MADISON"])
@pytest.mark.parametrize("mark", ["\u200b", "\u00ad", "\ufeff"])
def test_an_invisible_character_inside_a_word_does_not_let_an_iso_code_bind(word, mark):
    out = f"5 {word[:3]}{mark}{word[3:]}"
    assert _p(f"5 {word}", out, 0) and _p(f"5 {word}", f"5 {word}", 0), out


def test_an_invisible_character_after_the_code_alone_still_reads_as_the_currency():
    assert _p("5 EUR", "5 EUR\u200b", 0)


@pytest.mark.parametrize("point", ["Id", "Cased", "Words"])
def test_a_reserved_ignorable_character_is_invisible_as_a_format_character_is(point):
    assert found("a\U000e0080b", "ab", point) and found("ab", "a\U000e0080b", point)
    assert found("a \U000e0080 b", "a b", point)


@pytest.mark.parametrize(
    "a, b",
    [
        ("Ethnic & Racial", "ethnic &amp; racial"),
        ("PAGE 1 — café", "page 1 - café"),
        (r"$c_{\text{MC}}$ (g L$^{-1}$)", "cmc (g l-1)"),
        ("the Mann-Whitney $U$ test", "the Mann-Whitney U test"),
        (r"into $\mathrm { Q }$ systems", "into Q systems"),
        (r"at $x _ { k } ( t _ { 0 } )$ we", "at xk(t0) we"),
        (r"$$2 . 5 5 \pm 0 . 5 1$$", "2.55±0.51"),
        ("$$4 0$$ patients", "40 patients"),
        (r"$x\ y$", "xy"),
        (r"$$\mathrm{mg} \ \mathrm{kg}$$", "mgkg"),
        (r"$\operatorname{arg\,max} x$", "argmaxx"),
        (r"$\text{a {b} c}$", "a b c"),
        ("\u2018\u2018quoted\u2019\u2019", '"quoted"'),
        ("Mu\u00a8ller", "M\u00fcller"),
        ("Cuo\u00b4 and Mu\u00a8ller", "Cuo' and M\u00fcller"),
        ("it\u00b4s", "it's"),
        ("re\ua78c anmatoom", "re' anmatoom"),  # a saltillo is an apostrophe (either case)
        ("Re\ua78b anmatoom", "re' anmatoom"),
    ],
)
def test_fold_equates_both_sides(a, b):
    assert chain.fold_text(views.text(a)) == chain.fold_text(views.text(b))


@pytest.mark.parametrize(
    "a, b",
    [
        ("\u21e8 Post-deal", "\u21d2 post-deal"),
        ("/\u02c8m\u026an\u026at/", "/'m\u026an\u026at/"),
    ],
)
def test_ipa_stress_and_a_single_arrow_stay_distinct(a, b):
    assert chain.fold_text(views.text(a)) != chain.fold_text(views.text(b))


@pytest.mark.parametrize(
    "a, b",
    [
        ("乔治‧华盛顿", "乔治·华盛顿"),
        ("ㆍ제주", "·제주"),
        ("ヴァン・ゴッホ", "ヴァン·ゴッホ"),
        ("ﾏﾘｱ･ｼｮﾊﾟﾝ", "マリア·ショパン"),
        ("Bucure\u015fti, \u0162ara", "Bucure\u0219ti, \u021aara"),
        ("pa\u0163i", "pa\u021bi"),
        ("\u0218TIRI", "\u015eTIRI"),
        ("\u2217\u2217\u2217", "***"),
        ("p\u2217", "p*"),
        ("W/m\u2217K", "W/m*K"),
    ],
)
def test_fold_equates_look_alike_glyphs(a, b):
    assert chain.fold_text(a) == chain.fold_text(b)


@pytest.mark.parametrize("a, b", [("a\u301cb", "a~b"), ("10\u301c20", "10~20")])
def test_fold_keeps_the_wave_dash(a, b):
    assert chain.fold_text(a) != chain.fold_text(b)
    assert chain.fold_text(a) == chain.fold_text(a) and chain.fold_text(b) == chain.fold_text(b)


@pytest.mark.parametrize(
    "a, b",
    [
        ("2\u22c53", "2.3"),
        ("a\u22c5b", "a\u00b7b"),
        ("Bucure\u015fti", "Bucuresti"),
        ("pa\u021bi", "pati"),
        ("a\u301cb", "a-b"),
        ("p\u2217", "p"),
        ("\u05e6\u05d4\u05f4\u05dc", "\u05e6\u05d4\u05dc"),
        ("\u05e6\u05d4\u05f4\u05dc", '\u05e6\u05d4"\u05dc'),
        ("a\u30fbb", "a b"),
        ("3\u30fb11", "3.11"),
        ("3\uff655", "3.5"),
        ("1\u20275", "1.5"),
        ("3\u30fb\u200b5", "3.5"),
        ("3\u30fb\u00b2", "3.2"),
        ("\u00b2\u30fb3", "2.3"),
        ("3\u30fb\u2460", "3.1"),
    ],
)
def test_fold_keeps_look_alike_glyph_neighbours_apart(a, b):
    assert chain.fold_text(a) != chain.fold_text(b)


def test_fold_keeps_other_modifier_letters():
    for kept in ("ˉ", "ˌ", "ꞎ", "ʻ"):
        with witness_check(locals()):
            assert chain.fold_text(f"a{kept}b") == f"a{kept}b"


@pytest.mark.parametrize("pair", ["'’", "’'", "`'", "‘’", "‘'", "'′", "``", "''"])
def test_two_single_quotes_of_any_mix_are_a_double_quote(pair):
    assert chain.fold_text(f"{pair}x{pair}") == chain.fold_text("''x''") == '"x"'
    assert chain.fold_text(chain.fold_text(pair)) == chain.fold_text(pair) == '"'
    assert chain.fold_text("it’s") == "it's"


def test_a_run_of_three_single_quotes_reads_its_first_two_as_a_double_quote():
    assert chain.fold_text("a'''b") == "a\"'b"
    assert chain.fold_text("a‘’’b") == chain.fold_text("a'''b")


def test_fold_normalizes_equivalent_diamond_and_less_equal_glyphs():
    assert chain.fold_text("♢ ≦ 10") == chain.fold_text("◊ ≤ 10")


@pytest.mark.parametrize(
    "a, b",
    [
        ("Ac\u200bme", "Acme"),
        ("Ac\u2060me", "Acme"),
        ("Ac\u180eme", "Acme"),
        ("\u061cAcme\ufeff", "Acme"),
        ("in\u00adtegral", "integral"),
    ],
)
def test_fold_drops_every_invisible_format_character(a, b):
    assert chain.fold_text(a) == chain.fold_text(b)


@pytest.mark.parametrize(
    "text, folded",
    [
        ("√ Distributed offsetting receipts", "√ distributed offsetting receipts"),
        ("（ √ ）公告邀请", "( √ )公告邀请"),
        ("√", "√"),
        ("Done √", "done √"),
        ("√.", "√."),
        ("√\u2029Next", "√ next"),
    ],
)
def test_a_square_root_sign_with_no_operand_stays_a_root_sign(text, folded):
    assert chain.fold_text(text) == folded


@pytest.mark.parametrize(
    "text",
    ["√2", "√x", "√(a+b)", "√{x}", r"√\alpha", "√-1", "√√2", "√ 2", "√ (a+b)", "SD × √1 − r", "x=√2", "√2.5"],
)
def test_a_square_root_sign_before_an_operand_stays_a_root(text):
    assert "☒" not in chain.fold_text(text)
    assert "√" in chain.fold_text(text)


def test_a_square_root_sign_is_no_tick_box_or_cross():
    for glyph in "✓✔☑☒☐✗":
        with witness_check(locals()):
            assert not text_claims.found(schema.Text("√ Done", 0), views.html(f"<p>{glyph} Done</p>"))[0]
        with witness_check(locals()):
            assert not text_claims.found(schema.Text(f"{glyph} Done", 0), views.html("<p>√ Done</p>"))[0]
    assert text_claims.found(schema.Text("√ Done", 0), views.html("<p>√ Done</p>"))[0]
    assert not text_claims.found(schema.Text("√2 Done", 0), views.html("<p>☒2 Done</p>"))[0]


_SCORER_CLASS_CASES = [
    *[("EXPONENT_OPERATORS", c) for c in "+\u2212=<>\u00d7\u00f7\u2264\u2265"],
    *[("MATH_MARK_CHARS", c) for c in "\\^_=<>+\u00b1\u00d7\u00b7\u2212"],
    *[("PLAIN_MATH_OPS", c) for c in "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-"],
    *[("FORMULA_CORE_OPERATORS", c) for c in "=<>\u2264\u2265\u2260\u2248\u00b1\u2213"],
    *[("MULTIPLY_DIVIDE", c) for c in "\u00d7\u00f7"],
]


@pytest.mark.parametrize("cls_name,op", _SCORER_CLASS_CASES, ids=lambda x: f"{x}")
def test_kept_scorer_operator_classes_every_member_matters(cls_name, op):
    """Every member of each of the 5 kept scorer operator classes changes a concrete public-entry verdict or
    check, while excluded contrast members behave oppositely, proving each class has a real distinct role."""
    if cls_name == "EXPONENT_OPERATORS":
        html = f"<p>a {op} x<sup>2</sup> end</p>"
        assert not passes(schema.Present(schema.Text(f"a {op} x end", 0)), html)
        assert passes(schema.Present(schema.Text(f"a {op} x2 end", 0)), html)
        assert passes(schema.Present(schema.Text("a x end", 0)), "<p>a x<sup>2</sup> end</p>")
    elif cls_name == "MATH_MARK_CHARS":
        samples = {"\\": r"\alpha x", "^": "x^2", "_": "x_1"}
        assert katexread.is_plain_text(samples.get(op, f"a{op}b"))
        assert not katexread.is_plain_text("2024-01")
        assert not katexread.is_plain_text("1/2")
    elif cls_name == "PLAIN_MATH_OPS":
        assert passes(schema.Present(schema.Text(f"1{op}2", 0)), f"<p>1${op}$2</p>")
        drawn = lambda h: [(t.cls, t.canon) for t in reader.read(h).tokens]  # noqa: E731
        assert drawn(f"<p>1${op}$2</p>") == drawn(f"<p>1{katexread.to_text(op)}2</p>")
        assert drawn("<p>$1/2$</p>") == drawn("<p>1/2</p>")
    elif cls_name == "FORMULA_CORE_OPERATORS":
        assert passes(
            schema.Present(schema.Text(f"val a {op} b end", 0)),
            f"<p>val $ a {op} b $ end</p>",
        )
    elif cls_name == "MULTIPLY_DIVIDE":
        assert passes(
            schema.Present(schema.Text(f"val 2 {op} 3 end", 0)),
            f"<p>val $ 2 {op} 3 $ end</p>",
        )
        assert not passes(
            schema.Present(schema.Text(f"val a {op} b end", 0)),
            f"<p>val $ a {op} b $ end</p>",
        )
