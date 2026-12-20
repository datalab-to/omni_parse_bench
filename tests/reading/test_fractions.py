"""Vulgar fractions, Unicode case fractions, mixed numbers, and units after fractions (A2, A4, D2, D14)."""

import unicodedata

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.matching import found
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.classes import FRACTION_SLASH_CHAR, fraction_parts, is_fraction_glyph
from omni_parse_bench.scorers.unit_tests import schema, text_claims

_SUP_DIGITS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUB_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")

_FRACTION_GLYPHS = [chr(cp) for cp in range(0x110000) if is_fraction_glyph(chr(cp))]
_LEFT_CONTEXTS = ("a", "1", "\u2080", "\u00b2", "\u2460", "\u00bd", "a ", ".", "")
_FRAC_FORMS = ("plain", "case_slash", "case_fracslash", "html_sup_sub", "tex")

_QUARTER = [
    "1/4",
    "¼",
    "¹/₄",
    "¹⁄₄",
    "<sup>1</sup>/<sub>4</sub>",
    "<sup>1</sup>⁄<sub>4</sub>",
    "$\\frac{1}{4}$",
]
_MIXED = ["1 1/4", "1¼", "1¹/₄", "1<sup>1</sup>/<sub>4</sub>", "1<sup>1</sup>⁄<sub>4</sub>"]


def _present(gold: str, page: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


def _p(gold: str, page: str, k: int) -> bool:
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


def _format_frac(num: int, den: int, form: str) -> str:
    n, d = str(num), str(den)
    if form == "plain":
        return f"{n}/{d}"
    if form == "case_slash":
        return f"{n.translate(_SUP_DIGITS)}/{d.translate(_SUB_DIGITS)}"
    if form == "case_fracslash":
        return f"{n.translate(_SUP_DIGITS)}{FRACTION_SLASH_CHAR}{d.translate(_SUB_DIGITS)}"
    if form == "html_sup_sub":
        return f"<sup>{n}</sup>/<sub>{d}</sub>"
    return rf"$\frac{{{n}}}{{{d}}}$"


@settings(max_examples=30, deadline=None)
@given(frac=st.sampled_from(_FRACTION_GLYPHS), left=st.sampled_from(_LEFT_CONTEXTS))
@example(frac="\u00bc", left="a")
@example(frac="\u00bc", left="1")
@example(frac="\u00bc", left="\u2460")
@example(frac="\u215f", left="")
def test_vulgar_fraction_tokens_concatenate_to_drawn_text(frac: str, left: str) -> None:
    """D2: vulgar fraction glyphs across every left context never duplicate or drop drawn text."""
    s = left + frac
    doc = reader.read(f"<p>{s}</p>")
    assert doc.text == s
    assert "".join(t.text for t in doc.tokens) == s


@settings(max_examples=25, deadline=None)
@given(
    num=st.integers(1, 9),
    den=st.integers(2, 9),
    s1=st.sampled_from(_FRAC_FORMS[:-1]),
    s2=st.sampled_from(_FRAC_FORMS),
)
@example(num=1, den=4, s1="plain", s2="case_slash")
@example(num=1, den=4, s1="case_fracslash", s2="html_sup_sub")
@example(num=1, den=4, s1="plain", s2="tex")
def test_fraction_spelling_equivalence_and_digit_fidelity(num: int, den: int, s1: str, s2: str) -> None:
    """A2/A4: all spellings of n/d match at k=0 and changing numerator or denominator fails."""
    g = _format_frac(num, den, s1)
    p = _format_frac(num, den, s2)
    with witness_check(locals()):
        assert _present(f"a {g} b", f"a {p} b")
        bad_den = den + 1 if den < 9 else 2
        assert not _present(f"a {g} b", f"a {_format_frac(num, bad_den, s2)} b")


def test_vulgar_fraction_quantity_vs_held_roles():
    """D14: fraction glyphs are Qty standalone or after bare integer, Word when glued to letters,
    Sym for ⅟."""
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>\u00bc</p>").tokens] == [
        ("Qty", "\u00bc", "1/4"),
    ]
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>1\u00bc</p>").tokens] == [
        ("Qty", "1", "1"),
        ("Qty", "\u00bc", "1/4"),
    ]
    for word in ("a", "x1"):
        assert [(t.cls, t.text, t.canon) for t in reader.read(f"<p>{word}\u00bc</p>").tokens] == [
            ("Word", f"{word}\u00bc", f"{word}\u00bc"),
        ]
    for left in ("\u2080", "\u00b2", "\u2460", "\u00bd"):
        toks = reader.read(f"<p>{left}\u00bc</p>").tokens
        assert (toks[-1].cls, toks[-1].text, toks[-1].canon) == ("Qty", "\u00bc", "1/4"), left
        assert "".join(t.text for t in toks[:-1]) == left and "/4" not in "".join(t.canon for t in toks[:-1])
    assert [(t.cls, t.text, t.canon) for t in reader.read("<p>\u215f</p>").tokens] == [
        ("Sym", "\u215f", "1/"),
    ]
    for cp in (0xBC, 0xBD, 0xBE, *range(0x2150, 0x215F)):
        glyph = chr(cp)
        for word in ("x1", "a12"):
            held = [(t.cls, t.text) for t in chain.tokens_of_gold(f"{word}{glyph}")]
            assert held == [("Word", f"{word}{glyph}")], held
            mixed = [(t.cls, t.text) for t in chain.tokens_of_gold(f"1{glyph}")]
            assert [c for c, _ in mixed] == ["Qty", "Qty"], mixed


@pytest.mark.parametrize("whole", [False, True])
def test_case_fraction_preserves_each_characters_marks(whole):
    html = "<p>" + ("1" if whole else "") + "<b>¹</b><i>/</i><u>₄</u></p>"
    result = reader.read(html).tokens
    assert all(len(token.text) == len(token.marks) for token in result)
    assert [t.canon for t in result] == (["1", "1/4"] if whole else ["1/4"])
    assert all(m in got for m, got in zip(("bold", "italic", "underline"), result[-1].marks, strict=True))


@pytest.mark.parametrize("fraction", ["¹/₄", "¹⁄₄", "¹²/₃₄", "1¹/₄", "<sup>1</sup>/<sub>4</sub>"])
def test_fraction_readings_have_one_mark_per_character(fraction):
    for tokens in (chain.tokens_of_gold(fraction), chain.tokens_of_output(f"<p>{fraction}</p>")):
        with witness_check(locals()):
            assert all(len(t.text) == len(t.marks) for t in tokens)


@pytest.mark.parametrize("gold", ["1/4", "¼", "¹/₄", "¹⁄₄"])
@pytest.mark.parametrize("page", _QUARTER)
@pytest.mark.parametrize("k", [0, 2])
def test_the_spellings_of_a_quarter_are_one_value(gold, page, k):
    assert _present(f"das Endglied {gold} so lang", f"das Endglied {page} so lang", k)


@pytest.mark.parametrize("gold", _MIXED[:3])
@pytest.mark.parametrize("page", _MIXED)
def test_a_mixed_number_has_the_same_value_in_every_spelling(gold, page):
    assert _present(f"a {gold} b", f"a {page} b")


def test_a_longer_case_fraction_is_one_fraction():
    assert _present("a 12/34 b", "a ¹²/₃₄ b")
    assert _present("a ¹²/₃₄ b", "a <sup>12</sup>/<sub>34</sub> b")
    assert _present("a ¹²/₃₄ b", "a 12/34 b")


@pytest.mark.parametrize(
    "gold,page",
    [
        ("a 1/4 b", "a ¹/₅ b"),
        ("a 1/4 b", "a ²/₄ b"),
        ("a ¹/₄ b", "a <sup>1</sup>/<sub>5</sub> b"),
        ("a 1 1/4 b", "a 1<sup>1</sup>/<sub>5</sub> b"),
        ("a 1 1/4 b", "a 2<sup>1</sup>/<sub>4</sub> b"),
        ("a 1/4 b", "a ³/₄ b"),
    ],
)
def test_a_changed_digit_is_a_changed_value(gold, page):
    assert not _present(gold, page)


def test_an_exponent_over_a_unit_keeps_its_verdict():
    assert _present("a m²/s b", "a m<sup>2</sup>/s b")
    assert _present("a x²/y b", "a x<sup>2</sup>/y b")
    assert not _present("a m²/s b", "a m<sup>3</sup>/s b")


@pytest.mark.parametrize(
    "page",
    ["a x²/₄ b", "a m<sup>2</sup>/<sub>4</sub> b", "a ¹ /₄ b", "a ¹/ ₄ b"],
)
def test_it_is_narrow(page):
    assert not _present("a 1/4 b", page)


def test_a_raised_numerator_over_a_plain_denominator_reads_as_the_plain_digits():
    assert _present("a 1/4 b", "a ¹/4 b")


@pytest.mark.parametrize("digit", ["1", "١", "১"])
def test_raised_fraction_numerators_keep_their_numeral_system(digit):
    page = f"<sup>{digit}</sup>/₄"
    assert _present(f"{digit}/4", page)
    if digit != "1":
        assert not _present("1/4", page)


def test_case_fractions_and_mixed_math_exponents():
    for h in ("<p>¹/₄</p>", "<p><sup>1</sup>/<sub>4</sub></p>"):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Qty", "1/4", frozenset()),
        ]
    stacked = reader.read(r"<p>$\frac{1}{4}$</p>").tokens
    assert [(t.cls, t.canon, t.markup) for t in stacked if t.cls != reader.SPACE] == [
        ("Qty", "1/4", frozenset()),
    ]
    assert [t.cls for t in stacked] == [reader.SPACE, "Qty", reader.SPACE]
    for h in ("<p>1¹/₄</p>", "<p>1<sup>1</sup>/<sub>4</sub></p>"):
        assert [(t.cls, t.canon, t.markup) for t in reader.read(h).tokens] == [
            ("Qty", "1", frozenset()),
            ("Qty", "1/4", frozenset()),
        ]
    assert [(t.cls, t.canon, t.markup) for t in reader.read("<p>10$^5$</p>").tokens] == [
        ("Qty", "10", frozenset()),
        ("Qty", "5", frozenset({"sup"})),
    ]


def test_a_fraction_reads_as_its_glyph_in_every_writing():
    def drawn(html: str) -> list[tuple[str, str]]:
        return [(t.cls, t.canon) for t in reader.read(html).tokens if t.cls != reader.SPACE]

    glyphs = [chr(c) for c in range(0x80, 0x2200) if (fp := fraction_parts(chr(c))) is not None and fp[1]]
    assert glyphs
    for glyph in glyphs:
        n, d = fraction_parts(glyph)
        want = drawn(f"<p>a 3 {glyph} b</p>")
        assert ("Qty", f"{n}/{d}") in want, unicodedata.name(glyph)
        assert drawn(f"<p>a 3 {n}{FRACTION_SLASH_CHAR}{d} b</p>") == want, glyph
        assert drawn(f"<p>a $3\\frac{{{n}}}{{{d}}}$ b</p>") == want, glyph
        assert drawn(f"<p>a $\\frac{{{n}}}{{{d}}}M$ b</p>") == drawn(f"<p>a {glyph}M b</p>"), glyph


@pytest.mark.parametrize(
    "gold, out, point, k",
    [("1½", "1 1/2", "Cased", 0), ("1½ kg", "1 1/2 kg", "Cased", 0)],
)
def test_a_fraction_glyph_is_the_spelled_fraction(gold, out, point, k):
    assert found(gold, out, point, k) and found(out, gold, point, k)


@pytest.mark.parametrize("gold, out", [("1½ 万", "1½万"), ("1½万", "1½ 万")])
def test_the_blank_between_a_fraction_glyph_and_a_magnitude_costs_one(gold, out):
    assert not found(gold, out, "Cased", 0) and found(gold, out, "Cased", 1)


def test_a_glued_unit_after_a_spelled_fraction_is_a_role_change():
    for gold, out in (("1½ kg", "1 1/2kg"), ("1 1/2kg", "1½ kg")):
        assert not found(gold, out, "Cased", 0) and found(gold, out, "Cased", 1)


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [("1½", "1 1/2"), ("1 1/2", "1½"), ("2¾ cups", "2 3/4 cups"), ("1½ kg", "1 1/2 kg")],
)
def test_a_mixed_number_glyph_equals_the_spelled_fraction_at_cased_and_words(gold, out, point):
    assert found(gold, out, point, 0)


@pytest.mark.parametrize("gold, out", [("1½", "1½"), ("1½ kg", "1½ kg"), ("1/2 kg", "1/2 kg"), ("½", "½")])
def test_a_fraction_glyph_still_equals_itself(gold, out):
    assert found(gold, out, "Cased", 0)


@pytest.mark.parametrize(
    "gold, out",
    [("€1½ W·K-1", "€1½W·K−1"), ("1½ W·K-1", "1½W·K-1"), ("1½ nM", "1½nM"), ("½ nM", "½nM")],
)
def test_a_mixed_number_with_a_glued_unit_is_one_edit_from_the_spaced_unit(gold, out):
    for a, b in ((gold, out), (out, gold)):
        assert not _p(a, b, 0)
    assert _p("1½ nM", "1½nM", 1) and _p("1½nM", "1½ nM", 1) and _p("1½ W·K-1", "1½W·K-1", 1)


def test_a_glued_unit_after_a_fraction_glyph_keeps_its_letters():
    assert not _p("1½ nM", "1½mM", 1) and not _p("½ nM", "½mM", 1) and not _p("1½nM", "11/2nM", 1)


@pytest.mark.parametrize("gold, out", [("½ W·K-1", "½W·K-1"), ("1/2 W·K-1", "1/2W·K-1")])
def test_the_blank_before_a_unit_chain_after_a_fraction_is_one_edit(gold, out):
    for a, b in ((gold, out), (out, gold)):
        assert not _p(a, b, 0) and _p(a, b, 1)


def test_the_exponent_stays_exact():
    assert not _p("½ W·K-1", "½W·K-2", 1) and not _p("½ W·K-1", "½W·K", 1)
