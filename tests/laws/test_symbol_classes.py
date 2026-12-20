"""Symbol-class table sets, character-class partition properties, and KaTeX operator names
(`reading/classes.py`, `docs/scoring/laws.md`)."""

from __future__ import annotations

import re

import pytest
import unicodedata2 as unicodedata
from support.witness import witness_check

from omni_parse_bench.math.katex import KATEX
from omni_parse_bench.reading import classes, reader
from omni_parse_bench.reading import classes as C
from omni_parse_bench.reading.classes import KATEX_OPERATOR_NAMES

CLASS_SETS = [
    ("ARITHMETIC_SIGNS", "+-\u2212\ufe63\uff0b\uff0d"),
    (
        "CHECKED_BOXES_AND_MARKS",
        "\u22a0\u25a0\u25a3\u25c9\u25cf\u25fc\u2611\u2612\u2613\u2705\u2713\u2714\u2715\u2716\u2717\u2718\u274c\u2b1b\U0001f5f9",
    ),
    ("CLOSING_QUOTES", "\"'\xbb\u2019\u201c\u201d\u203a"),
    ("CODE_PUNCT", "-/_\xb7"),
    ("CODE_SEPARATORS", ",-./:;_\u2010\u2011"),
    ("DAGGERS", "\xa7\xb6\u2020\u2021"),
    ("DASHES", "\u2010\u2011\u2012\u2013\u2014\u2015"),
    ("DECIMAL_POINTS", ".\uff0e"),
    ("DIGIT_MARKS", "',.\uff0e"),
    ("EXPONENT_OPERATORS", "+<=>\xd7\xf7\u2212\u2264\u2265"),
    ("GROUP_SPACES", " \xa0\u2009\u202f"),
    ("HYPHENS", "-\u2010\u2011"),
    ("INVISIBLES_LINT", "\xad\u0640\u200b\u200e\u200f\u2060\ufeff"),
    ("MATH_MARK_CHARS", "+<=>\\^_\xb1\xb7\xd7\u2212"),
    ("MATH_PRIMES", "'\u2032"),
    ("NON_ASCII_GROUP_SPACES", "\xa0\u2009\u202f"),
    ("PLAIN_MATH_OPS", "+-<=>\xb1\xd7\xf7\u2212\u2213\u2248\u2260\u2264\u2265"),
    ("PLAIN_SPACES", " \xa0"),
    ("RAISED_EXPONENT_SIGNS", "+\u2212\ufe63\uff0b\uff0d"),
    ("TIMES_LETTERS", "Xx\xd7\u0425\u0445"),
    ("UNIT_PRODUCT_SIGNS", "/\xb7\xd7\u2219\u22c5"),
    ("WRAP_HYPHENS", "-\xad\u2010\u2011\u2012\u2013\u2014\ufe63\uff0d"),
]


@pytest.mark.parametrize("name, chars", CLASS_SETS)
def test_a_symbol_class_holds_exactly_its_listed_characters(name, chars):
    assert set(getattr(C, name)) == set(chars), (name, sorted(set(getattr(C, name)) ^ set(chars)))




def test_any_dash_family_dash_in_footnote_range_is_a_free_mark():
    from metamorphic.gate1 import present

    for d in C.DASH_FAMILY:
        with witness_check(locals()):
            assert present("Smith and Jones", f"<p>Smith [3{d}5] and Jones</p>"), (
                f"footnote range [3{d}5] must be free"
            )


def test_unit_product_signs_in_mathread_unit_chain():
    from metamorphic.gate1 import present

    for sep in C.UNIT_PRODUCT_SIGNS:
        with witness_check(locals()):
            assert present(f"5 kg{sep}m\u207b\u00b3", f"<p>5 $kg{sep}m^{{-3}}$</p>"), (
                f"unit product separator {sep!r} failed"
            )


def test_thin_spaces_join_prose_flat_wraps():
    from metamorphic.gate1 import present

    for sp in C.GROUP_SPACES:
        with witness_check(locals()):
            assert present("developers", f"<p>develop-{sp}ers</p>"), (
                f"flat wrap with U+{ord(sp):04X} must join"
            )



_ALL = [chr(i) for i in range(0x110000) if not 0xD800 <= i < 0xE000]
# Unicode White_Space: the blank set (the controls U+001C to U+001F are not in it)
_SPACES = [
    chr(c)
    for c in (
        *range(0x9, 0xE),
        0x20,
        0x85,
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
    )
]
_CONTROLS = [chr(c) for c in range(0x1C, 0x20)]
_ACCENTS = list(classes.SPACING_ACCENTS)
_DRAWS = ("L", "M", "N", "P", "S")


def _cls(text: str) -> list[str]:
    return [t.cls for t in reader.tokenize(text)]


def test_a_letter_a_digit_and_a_space_are_never_the_same_character():
    """Every character has one class: the letter, digit and space sets are pairwise disjoint."""
    offenders = [
        c for c in _ALL if sum((classes.is_letter(c), classes.is_decimal(c), classes.is_blank(c))) > 1
    ]
    with witness_check(locals()):
        assert offenders == [], [hex(ord(c)) for c in offenders]


def test_a_spacing_accent_is_alphabetic_only_as_a_modifier_letter():
    """The accent class takes a spacing accent out of the letters: where the two sets meet, the character is a
    modifier letter with no base."""
    overlap = [c for c in _ACCENTS if classes.is_letter(c) and unicodedata.category(c) != "Lm"]
    with witness_check(locals()):
        assert overlap == [], overlap


def test_a_spacing_accent_is_never_a_space():
    """An accent draws: it is not in the space set, and not a blank or invisible character."""
    blank = [c for c in _ACCENTS if classes.is_blank(c) or classes.is_invisible_or_blank(c)]
    with witness_check(locals()):
        assert blank == [], blank


def test_a_spacing_accent_is_a_modifier_glyph_with_no_base_letter():
    """Every spacing accent is a spacing modifier or modifier symbol, not a combining mark."""
    wrong = [c for c in _ACCENTS if unicodedata.category(c) not in ("Sk", "Lm")]
    with witness_check(locals()):
        assert wrong == [], wrong


def test_a_spacing_accent_alone_is_a_visible_token_and_never_a_blank():
    """An accent alone is one token that holds it, and that token is not a blank."""
    bad = [c for c in _ACCENTS if [(t.text, t.cls != "Space") for t in reader.tokenize(c)] != [(c, True)]]
    with witness_check(locals()):
        assert bad == [], bad


def test_deleting_a_spacing_accent_costs_one_edit_like_a_letter():
    """An accent is an editable letter-like cell: a claim with one more accent than the page is found at one
    edit and not at none, as for a letter."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import schema, text_claims

    def found(claim, k):
        return text_claims.present(schema.Present(schema.Text(claim, k)), views.html("<p>abcd</p>"))[0]

    bad = [c for c in _ACCENTS if (found(f"ab{c}cd", 0), found(f"ab{c}cd", 1)) != (False, True)]
    with witness_check(locals()):
        assert bad == [], bad


def test_a_spacing_accent_joins_the_letters_around_it():
    """An accent between Latin letters is inside their token, as a letter's own mark."""
    split = [c for c in _ACCENTS if len(reader.tokenize(f"a{c}b")) != 1]
    with witness_check(locals()):
        assert split == [], split


def test_only_a_space_character_is_blank():
    """No character that draws ink (a letter, mark, number, punctuation or symbol) is in the space set."""
    drawing = [c for c in _SPACES if unicodedata.category(c)[0] in _DRAWS]
    with witness_check(locals()):
        assert drawing == [], [hex(ord(c)) for c in drawing]


def test_every_space_character_draws_no_ink():
    """Every character of the space set is a separator or a control character."""
    ink = [c for c in _SPACES if unicodedata.category(c) not in ("Zs", "Zl", "Zp", "Cc")]
    with witness_check(locals()):
        assert ink == [], [hex(ord(c)) for c in ink]


def test_a_space_always_splits_the_tokens_around_it():
    """A space character is never inside a token: `a b` has the blank as a token of its own."""
    joined = [c for c in _SPACES if len(reader.tokenize(f"a{c}b")) == 1]
    with witness_check(locals()):
        assert joined == [], [hex(ord(c)) for c in joined]


@pytest.mark.parametrize("mark", [",", ";", "!", "?"])
def test_punctuation_between_letters_splits_the_tokens(mark):
    """Punctuation is not a letter: between two letters it stands as a token of its own."""
    got = _cls(f"a{mark}b")
    with witness_check(locals()):
        assert got == ["Word", "Sym", "Word"], (mark, got)


def test_a_latin_letter_and_an_ascii_digit_are_words_and_quantities_of_one_token_each():
    """The letters and digits of one system are the characters that sit inside a token."""
    letters = [c for c in _ALL if c.isascii() and c.isalpha()]
    digits = [c for c in _ALL if c.isascii() and c.isdecimal()]
    bad = [c for c in letters if _cls(c + c) != ["Word"]] + [c for c in digits if _cls(c + c) != ["Qty"]]
    with witness_check(locals()):
        assert bad == [], bad


def test_a_page_of_spaces_and_punctuation_has_no_readable_token():
    """Space and punctuation draw nothing readable: a text of them has no word and no quantity."""
    text = " ,.;:!?\u00a0\t\n"
    got = {t.cls for t in reader.tokenize(text)}
    with witness_check(locals()):
        assert not got & {"Word", "Qty"}, got


def test_the_blank_set_is_unicode_white_space():
    """The characters `classes.is_blank` calls blank are exactly Unicode White_Space."""
    blank = {c for c in _ALL if classes.is_blank(c)}
    with witness_check(locals()):
        assert blank == set(_SPACES), sorted(hex(ord(c)) for c in blank ^ set(_SPACES))


# The ignored class is what draws nothing and is not White_Space. These 13 format characters
# (Prepended_Concatenation_Mark) draw an Arabic number sign, so by that definition they are not ignored.
_PREPENDED = {0x600, 0x601, 0x602, 0x603, 0x604, 0x605, 0x6DD, 0x70F, 0x890, 0x891, 0x8E2, 0x110BD, 0x110CD}
_IGNORED = [
    c
    for c in _ALL
    if unicodedata.category(c) in ("Cc", "Cf") and c not in _SPACES and ord(c) not in _PREPENDED
]


def test_a_character_that_draws_nothing_is_dropped_wherever_it_stands():
    """A control or format character that is not white space and draws nothing leaves the reading unchanged,
    inside a word too: `a<c>b` reads as `ab`."""
    want = [(t.canon, t.cls) for t in reader.tokenize("ab")]
    bad = [c for c in _IGNORED if [(t.canon, t.cls) for t in reader.tokenize(f"a{c}b")] != want]
    with witness_check(locals()):
        assert bad == [], [hex(ord(c)) for c in bad]

def test_the_operator_names_are_those_of_the_katex_bundle():
    src = KATEX.read_text(encoding="utf-8")
    names = set()
    for m in re.finditer(r'defineFunction\(\{\s*type: "op",\s*names: \[([^\]]*)\](.*?)\n\}\);', src, re.S):
        if "symbol: false" in m[2]:
            names |= set(re.findall(r'"\\\\([A-Za-z]+)"', m[1]))
    for m in re.finditer(r'defineMacro\("\\\\([A-Za-z]+)", "\\\\DOTSB\\\\operatorname\*', src):
        if not m[1].startswith("var") and m[1] != "mathop":
            names.add(m[1])
    names -= {"mathop"}  # (the command that makes any atom an operator, no operator's name)
    assert names == set(KATEX_OPERATOR_NAMES)
    assert {"sin", "log", "lim", "max", "Pr"} <= names and "is" not in names and "dx" not in names


def test_a_prose_word_is_two_letters_that_name_no_operator():
    from omni_parse_bench.math import mathspans

    for body in ("a_1+ab", "dx_1", "x_1 is", "a_1+ABC"):
        assert mathspans.has_bare_word(body), body
    for body in ("x_1 sin x", "x_1 log y", r"x_1 \alpha", "x^{abc}", r"\alpha^2+x_1"):
        assert not mathspans.has_bare_word(body), body

